import struct
p=r"D:\App Window\MOSS OCR Studio\data\models\paddleocr-vl-1.8-gguf\PaddleOCR-VL-1.8-GGUF.gguf"
f=open(p,'rb'); f.read(4); f.read(4)
def rs():
    n=struct.unpack('<Q',f.read(8))[0]; return f.read(n).decode('utf-8','replace')
fixed={0:1,1:1,2:2,3:2,4:4,5:4,6:4,7:4,10:8,11:8,12:8}
def val(t):
    if t in fixed: return struct.unpack({0:'<B',1:'<b',2:'<H',3:'<h',4:'<I',5:'<i',6:'<f',7:'<I',10:'<Q',11:'<q',12:'<d'}[t],f.read(fixed[t]))[0]
    if t==8: return rs()
    if t==9:
        et=struct.unpack('<I',f.read(4))[0]; n=struct.unpack('<Q',f.read(8))[0]
        if n>64:
            if et==8:
                for _ in range(n): rs()
            else: f.seek(n*fixed.get(et,1),1)
            return f'<array t{et} n={n}>'
        return [val(et) for _ in range(n)]
    raise Exception(t)
nt=struct.unpack('<Q',f.read(8))[0]; nkv=struct.unpack('<Q',f.read(8))[0]
for _ in range(nkv):
    k=rs(); t=struct.unpack('<I',f.read(4))[0]; v=val(t)
    if not k.startswith('tokenizer'): print(k,t,str(v)[:160])
