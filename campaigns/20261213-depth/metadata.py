import glob,struct,json,hashlib
for path in glob.glob('/data/bench-staging/bb-night-20261213/cache/*/*.gguf'):
 if not ('1.7B' in path or '3B-Instruct' in path): continue
 f=open(path,'rb')
 def read(fmt):return struct.unpack('<'+fmt,f.read(struct.calcsize('<'+fmt)))[0]
 def val(t):
  if t==8:return f.read(read('Q')).decode(errors='replace')
  if t==9:
   kind,n=read('I'),read('Q')
   for _ in range(n):val(kind)
   return
  return read({0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}[t])
 assert f.read(4)==b'GGUF'
 read('I');read('Q')
 info={}
 for i in range(read('Q')):
  key=val(8);v=val(read('I'))
  if key.endswith(('.context_length','add_bos_token','general.name')):info[key]=v
  if key=='tokenizer.chat_template':
   info['template_sha256']=hashlib.sha256(v.encode()).hexdigest()
   info['markers']=[x for x in ['<|im_start|>','<|im_end|>','<|start_header_id|>','<|end_header_id|>','<|eot_id|>','<think>'] if x in v]
 print(json.dumps([path,info]))
