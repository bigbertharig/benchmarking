//! Dense tied-embedding Qwen3 inference with Carillon butterfly reductions.
mod transport;
use mesh_engine::allreduce::Wire;
use std::{
    arch::aarch64::*,
    fs::File,
    io::{BufReader, Read},
    net::SocketAddr,
    time::Instant,
};
use transport::Mesh;
const Q: usize = 64;
#[repr(C)]
#[derive(Clone, Copy)]
struct Block {
    scale: f32,
    data: [i8; Q],
}
const EMPTY: Block = Block {
    scale: 0.,
    data: [0; Q],
};
type Reader = BufReader<File>;
fn floats(r: &mut Reader, n: usize) -> Vec<f32> {
    (0..n)
        .map(|_| {
            let mut b = [0; 4];
            r.read_exact(&mut b).unwrap();
            f32::from_le_bytes(b)
        })
        .collect()
}
fn quant(x: &[f32]) -> Vec<Block> {
    assert_eq!(x.len() % Q, 0);
    x.chunks_exact(Q)
        .map(|vals| {
            let max = vals.iter().fold(0f32, |a, b| a.max(b.abs()));
            let mut out = EMPTY;
            if max > 0. {
                out.scale = max / 127.;
                let inv = 127. / max;
                for (q, &f) in out.data.iter_mut().zip(vals) {
                    *q = (f * inv).round() as i8;
                }
            }
            out
        })
        .collect()
}
#[inline(always)]
fn dot(a: &Block, b: &Block) -> i32 {
    // Each 16-bit lane accumulates two signed products bounded by 127^2.
    // SAFETY: both arrays contain 64 bytes, each load stays within its block.
    unsafe {
        let mut acc = vdupq_n_s32(0);
        for i in [0, 16, 32, 48] {
            let x = vld1q_s8(a.data.as_ptr().add(i));
            let y = vld1q_s8(b.data.as_ptr().add(i));
            let z = vmull_s8(vget_low_s8(x), vget_low_s8(y));
            acc = vpadalq_s16(acc, vmlal_high_s8(z, x, y));
        }
        vaddvq_s32(acc)
    }
}
struct Mat {
    cols: usize,
    data: Vec<Block>,
}
impl Mat {
    fn load(r: &mut Reader, rows: usize, width: usize) -> Self {
        assert_eq!(width % Q, 0);
        let cols = width / Q;
        let mut data = vec![EMPTY; rows * cols];
        // SAFETY: repr(C), no padding, f32 and i8 accept every bit pattern.
        assert_eq!(size_of::<Block>(), 68);
        let raw = unsafe {
            std::slice::from_raw_parts_mut(data.as_mut_ptr().cast::<u8>(), data.len() * 68)
        };
        r.read_exact(raw).unwrap();
        Self { cols, data }
    }
    fn predict(&self, x: &[Block]) -> Vec<f32> {
        assert_eq!(x.len(), self.cols);
        self.data
            .chunks_exact(self.cols)
            .map(|row| {
                let mut acc = 0.;
                for (a, b) in row.iter().zip(x) {
                    acc += dot(a, b) as f32 * (a.scale * b.scale);
                }
                acc
            })
            .collect()
    }
    fn row(&self, i: usize) -> Vec<f32> {
        self.data[i * self.cols..(i + 1) * self.cols]
            .iter()
            .flat_map(|b| b.data.iter().map(move |&v| v as f32 * b.scale))
            .collect()
    }
}
fn norm(x: &mut [f32], scale: &[f32], eps: f32) {
    assert_eq!(x.len(), scale.len());
    let inv = (x.iter().map(|v| v * v).sum::<f32>() / x.len() as f32 + eps)
        .sqrt()
        .recip();
    for (v, s) in x.iter_mut().zip(scale) {
        *v *= inv * s;
    }
}
struct Layer {
    an: Vec<f32>,
    qn: Vec<f32>,
    kn: Vec<f32>,
    fnorm: Vec<f32>,
    q: Mat,
    k: Mat,
    v: Mat,
    o: Mat,
    gate: Mat,
    up: Mat,
    down: Mat,
    keys: Vec<Vec<f32>>,
    values: Vec<Vec<f32>>,
}
struct Model {
    rank: usize,
    n: usize,
    d: usize,
    h: usize,
    kv: usize,
    vocab: usize,
    eps: f32,
    base: f32,
    embed: Mat,
    final_norm: Vec<f32>,
    layers: Vec<Layer>,
}
impl Model {
    fn load(file: &str) -> Self {
        assert!(cfg!(target_endian = "little"));
        let mut r = BufReader::with_capacity(1024 * 1024, File::open(file).unwrap());
        let mut magic = [0; 8];
        r.read_exact(&mut magic).unwrap();
        assert_eq!(&magic, b"CPURING1");
        let [n, rank, d, ff, count, heads, kv, h, vocab] = std::array::from_fn(|_| {
            let mut b = [0; 4];
            r.read_exact(&mut b).unwrap();
            u32::from_le_bytes(b) as usize
        });
        assert!(
            matches!(n, 1 | 2 | 4 | 8)
                && rank < n
                && kv % n == 0
                && heads % kv == 0
                && vocab % n == 0
        );
        let cfg = floats(&mut r, 2);
        let embed = Mat::load(&mut r, vocab / n, d);
        let final_norm = floats(&mut r, d);
        let q = heads * h / n;
        let k = kv * h / n;
        let f = ff / n;
        let layers = (0..count)
            .map(|_| Layer {
                an: floats(&mut r, d),
                qn: floats(&mut r, h),
                kn: floats(&mut r, h),
                fnorm: floats(&mut r, d),
                q: Mat::load(&mut r, q, d),
                k: Mat::load(&mut r, k, d),
                v: Mat::load(&mut r, k, d),
                o: Mat::load(&mut r, d, q),
                gate: Mat::load(&mut r, f, d),
                up: Mat::load(&mut r, f, d),
                down: Mat::load(&mut r, d, f),
                keys: vec![],
                values: vec![],
            })
            .collect();
        assert_eq!(r.read(&mut [0]).unwrap(), 0);
        Self {
            rank,
            n,
            d,
            h,
            kv: kv / n,
            vocab,
            eps: cfg[0],
            base: cfg[1],
            embed,
            final_norm,
            layers,
        }
    }
    fn step(
        &mut self,
        token: usize,
        pos: usize,
        mesh: &mut Mesh,
        wire: Wire,
        emit: bool,
    ) -> (usize, f32) {
        let chunk = self.vocab / self.n;
        assert!(token < self.vocab && pos < 512);
        let mut x = if token / chunk == self.rank {
            self.embed.row(token % chunk)
        } else {
            vec![0.; self.d]
        };
        mesh.sum(&mut x, Wire::F32);
        let h = self.h;
        let rot: Vec<_> = (0..h / 2)
            .map(|j| (pos as f32 * self.base.powf(-2. * j as f32 / h as f32)).sin_cos())
            .collect();
        for layer in &mut self.layers {
            let mut z = x.clone();
            norm(&mut z, &layer.an, self.eps);
            let z = quant(&z);
            let mut query = layer.q.predict(&z);
            let mut key = layer.k.predict(&z);
            for (mat, scales) in [(&mut query, &layer.qn), (&mut key, &layer.kn)] {
                for head in mat.chunks_exact_mut(h) {
                    norm(head, scales, self.eps);
                    for (i, &(s, c)) in rot.iter().enumerate() {
                        let (a, b) = (head[i], head[i + h / 2]);
                        head[i] = a * c - b * s;
                        head[i + h / 2] = a * s + b * c;
                    }
                }
            }
            layer.keys.push(key);
            layer.values.push(layer.v.predict(&z));
            let group = query.len() / h / self.kv;
            let mut ctx = vec![0.; query.len()];
            for (i, head) in query.chunks_exact(h).enumerate() {
                let off = i / group * h;
                let mut scores: Vec<_> = layer
                    .keys
                    .iter()
                    .map(|k| {
                        head.iter()
                            .zip(&k[off..off + h])
                            .map(|(a, b)| a * b)
                            .sum::<f32>()
                            / (h as f32).sqrt()
                    })
                    .collect();
                let max = scores.iter().copied().fold(f32::NEG_INFINITY, f32::max);
                for p in &mut scores {
                    *p = (*p - max).exp();
                }
                let div = scores.iter().sum::<f32>();
                for (p, v) in scores.iter().zip(&layer.values) {
                    for j in 0..h {
                        ctx[i * h + j] += p / div * v[off + j];
                    }
                }
            }
            let mut out = layer.o.predict(&quant(&ctx));
            mesh.sum(&mut out, wire);
            for (v, a) in x.iter_mut().zip(out) {
                *v += a;
            }
            let mut z = x.clone();
            norm(&mut z, &layer.fnorm, self.eps);
            let z = quant(&z);
            let mut gate = layer.gate.predict(&z);
            for (g, u) in gate.iter_mut().zip(layer.up.predict(&z)) {
                *g = *g / (1. + (-*g).exp()) * u;
            }
            let mut out = layer.down.predict(&quant(&gate));
            mesh.sum(&mut out, wire);
            for (v, a) in x.iter_mut().zip(out) {
                *v += a;
            }
        }
        if !emit {
            return (0, 0.);
        }
        norm(&mut x, &self.final_norm, self.eps);
        let logits = self.embed.predict(&quant(&x));
        assert!(logits.iter().all(|s| s.is_finite()));
        let (id, &score) = logits
            .iter()
            .enumerate()
            .max_by(|a, b| a.1.total_cmp(b.1))
            .unwrap();
        let mut best = vec![0.; self.n * 2];
        best[self.rank * 2] = score;
        best[self.rank * 2 + 1] = (id + self.rank * chunk) as f32;
        mesh.sum(&mut best, Wire::F32);
        let pair = best
            .chunks_exact(2)
            .max_by(|a, b| a[0].total_cmp(&b[0]))
            .unwrap();
        (pair[1] as usize, pair[0])
    }
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    let load = Instant::now();
    let mut m = Model::load(&args[1]);
    let addresses: Vec<SocketAddr> = args[2].split(',').map(|s| s.parse().unwrap()).collect();
    assert_eq!(m.n, addresses.len());
    let wire = match &args[3][..] {
        "f32" => Wire::F32,
        "f16" => Wire::F16,
        "q8" => Wire::Q8,
        _ => panic!(),
    };
    let prompt: Vec<usize> = args[4].split(',').map(|s| s.parse().unwrap()).collect();
    let count: usize = args[5].parse().unwrap();
    assert!(count > 0 && !prompt.is_empty() && count + prompt.len() <= 512);
    let load_ms = load.elapsed().as_secs_f64() * 1000.;
    let mut mesh = Mesh::connect(m.rank, &addresses);
    mesh.sum(&mut [0.; 64], Wire::F32);
    let begin = Instant::now();
    let mut token = 0;
    for pos in 0..prompt.len() + count - 1 {
        if pos < prompt.len() {
            token = prompt[pos];
        }
        let emit = pos + 1 >= prompt.len();
        let (id, score) = m.step(token, pos, &mut mesh, wire, emit);
        if emit {
            println!(
                "{{\"rank\":{},\"token\":{},\"logit\":{},\"elapsed_ms\":{},\"load_ms\":{}}}",
                m.rank,
                id,
                score,
                begin.elapsed().as_secs_f64() * 1000.,
                load_ms
            );
            token = id;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn neon_matches_signed_scalar_dot() {
        let mut a = EMPTY;
        let mut b = EMPTY;
        for i in 0..Q {
            a.data[i] = if i < 32 { 127 } else { -127 };
            b.data[i] = if i < 48 { -127 } else { 126 };
        }
        let expected: i32 = a
            .data
            .iter()
            .zip(b.data)
            .map(|(&x, y)| x as i32 * y as i32)
            .sum();
        assert_eq!(dot(&a, &b), expected);
        assert_eq!(dot(&a, &a), 64 * 127 * 127);
    }
    #[test]
    fn quant_zeros_and_signed_peaks() {
        let mut x = [0.; 128];
        x[65] = -3.;
        x[76] = 3.;
        let q = quant(&x);
        assert_eq!(q[0].data, [0; 64]);
        assert_eq!(q[1].data[1], -127);
        assert_eq!(q[1].data[12], 127);
    }
}
