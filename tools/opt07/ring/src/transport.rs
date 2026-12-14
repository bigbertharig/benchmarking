use mesh_engine::allreduce::{Exchange, Wire, butterfly_sum_wire, unpack_message};
use mesh_engine::fp16::{pack_f16_into, unpack_f16_into};
use mesh_engine::{EngineError, Result};
use std::io::{ErrorKind, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::time::{Duration, Instant};

const TIMEOUT: Duration = Duration::from_secs(60);

pub struct Mesh {
    rank: usize,
    links: Vec<Option<TcpStream>>,
    tx: Vec<u8>,
    rx: Vec<u8>,
}

fn configure(stream: &TcpStream) {
    stream.set_nonblocking(false).unwrap();
    stream.set_nodelay(true).unwrap();
    stream.set_read_timeout(Some(TIMEOUT)).unwrap();
    stream.set_write_timeout(Some(TIMEOUT)).unwrap();
}

impl Mesh {
    pub fn connect(rank: usize, addresses: &[SocketAddr]) -> Self {
        let n = addresses.len();
        assert!(matches!(n, 1 | 2 | 4 | 8) && rank < n);
        let mut mesh = Self {
            rank,
            links: (0..n).map(|_| None).collect(),
            tx: Vec::new(),
            rx: Vec::new(),
        };
        if n == 1 {
            return mesh;
        }
        assert!(addresses.iter().all(|a| !a.ip().is_unspecified()));
        let listener = TcpListener::bind(addresses[rank]).expect("bind mesh address");
        listener.set_nonblocking(true).unwrap();
        let deadline = Instant::now() + TIMEOUT;
        // Higher ranks dial lower ranks. The rank byte also disambiguates local tests.
        for (peer, addr) in addresses[..rank].iter().enumerate() {
            let mut stream = loop {
                match TcpStream::connect_timeout(addr, Duration::from_secs(1)) {
                    Ok(s) => break s,
                    Err(e) if Instant::now() >= deadline => panic!("connect {addr}: {e}"),
                    Err(_) => std::thread::sleep(Duration::from_millis(50)),
                }
            };
            configure(&stream);
            stream.write_all(&[rank as u8]).expect("send mesh rank");
            mesh.links[peer] = Some(stream);
        }
        let mut remaining = n - rank - 1;
        while remaining > 0 {
            assert!(
                Instant::now() < deadline,
                "rank {rank} missing {remaining} connections"
            );
            let (mut stream, remote) = match listener.accept() {
                Ok(pair) => pair,
                Err(e) if e.kind() == ErrorKind::WouldBlock => {
                    std::thread::sleep(Duration::from_millis(10));
                    continue;
                }
                Err(e) => panic!("accept mesh peer: {e}"),
            };
            if !addresses[rank + 1..].iter().any(|a| a.ip() == remote.ip()) {
                continue;
            }
            configure(&stream);
            stream
                .set_read_timeout(Some(Duration::from_secs(2)))
                .unwrap();
            let mut id = [0];
            if stream.read_exact(&mut id).is_err() {
                continue;
            }
            let peer = usize::from(id[0]);
            if peer <= rank
                || peer >= n
                || addresses[peer].ip() != remote.ip()
                || mesh.links[peer].is_some()
            {
                continue;
            }
            stream.set_read_timeout(Some(TIMEOUT)).unwrap();
            mesh.links[peer] = Some(stream);
            remaining -= 1;
        }
        mesh
    }

    pub fn sum(&mut self, values: &mut [f32], wire: Wire) {
        if self.links.len() > 1 {
            assert!(matches!(wire, Wire::F32 | Wire::F16 | Wire::Q8));
            butterfly_sum_wire(self.rank, self.links.len(), values, self, wire)
                .expect("mesh allreduce");
        }
    }

    // Every rank must issue identical lengths and wire formats in the same order.
    fn transfer(&mut self, peer: usize, packed: Option<&[u8]>) -> Result<()> {
        let stream = self.links[peer].as_mut().expect("mesh peer");
        let bytes = packed.unwrap_or(&self.tx);
        self.rx.resize(bytes.len(), 0);
        // Opposite ordering prevents two large blocking writes from deadlocking.
        if self.rank < peer {
            stream
                .write_all(bytes)
                .and_then(|_| stream.read_exact(&mut self.rx))
        } else {
            stream
                .read_exact(&mut self.rx)
                .and_then(|_| stream.write_all(bytes))
        }
        .map_err(|e| EngineError::Provider(format!("rank {} peer {peer}: {e}", self.rank)))
    }
}

impl Exchange for Mesh {
    fn swap(&mut self, peer: usize, send: &[f32], recv: &mut [f32]) -> Result<()> {
        assert_eq!(send.len(), recv.len());
        self.tx.resize(send.len() * 4, 0);
        for (chunk, value) in self.tx.chunks_exact_mut(4).zip(send) {
            chunk.copy_from_slice(&value.to_le_bytes());
        }
        self.transfer(peer, None)?;
        for (value, chunk) in recv.iter_mut().zip(self.rx.chunks_exact(4)) {
            *value = f32::from_le_bytes(chunk.try_into().unwrap());
        }
        Ok(())
    }

    fn swap_f16(&mut self, peer: usize, send: &[f32], recv: &mut [f32]) -> Result<()> {
        assert_eq!(send.len(), recv.len());
        self.tx.resize(send.len() * 2, 0);
        pack_f16_into(send, &mut self.tx);
        self.transfer(peer, None)?;
        unpack_f16_into(&self.rx, recv);
        Ok(())
    }

    fn swap_q8(
        &mut self,
        peer: usize,
        packed: &[u8],
        tail: usize,
        send: &[f32],
        recv: &mut [f32],
    ) -> Result<()> {
        assert_eq!(send.len(), recv.len());
        if tail != 0 {
            return Err(EngineError::InvalidConfig("mesh requires zero Q8 tail"));
        }
        self.transfer(peer, Some(packed))?;
        unpack_message(&self.rx, Wire::Q8, recv);
        Ok(())
    }
}
