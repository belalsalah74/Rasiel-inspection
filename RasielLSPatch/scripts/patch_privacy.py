#!/usr/bin/env python3
"""Disable Rasiel device-ID and payload-version telemetry in menu.dex.

MenuHost.l0() (heartbeat) and MenuHost.l5(int,String) (catch/hunt event
webhook) become no-ops. MenuHost.r5() and MenuHost.s5() return an empty
string as a defensive guard against future call sites. This prevents the
Android ID hash and payloadVersion readers from running.
"""
from __future__ import annotations
import hashlib, struct, sys, zlib
from pathlib import Path

def u16(b,o): return struct.unpack_from("<H",b,o)[0]
def u32(b,o): return struct.unpack_from("<I",b,o)[0]
def put_u32(b,o,v): struct.pack_into("<I",b,o,v)
def leb(b,p):
    v=s=0
    while True:
        x=b[p]; p+=1; v|=(x&127)<<s
        if x<128: return v,p
        s+=7
        if s>35: raise ValueError("invalid ULEB128")

def strings(data):
    n,off=u32(data,56),u32(data,60); out=[]
    for i in range(n):
        p=u32(data,off+i*4); _,p=leb(data,p); end=data.index(0,p)
        out.append(data[p:end].decode("utf-8","replace"))
    return out

def method_tables(data,ss):
    n,off=u32(data,64),u32(data,68)
    types=[ss[u32(data,off+i*4)] for i in range(n)]
    n,off=u32(data,72),u32(data,76); protos=[]
    for i in range(n):
        p=off+i*12; ret=u32(data,p+4); po=u32(data,p+8); args=[]
        if po:
            count=u32(data,po)
            args=[types[u16(data,po+4+j*2)] for j in range(count)]
        protos.append((types[ret],args))
    n,off=u32(data,88),u32(data,92); methods=[]
    for i in range(n):
        cls,proto,name=struct.unpack_from("<HHI",data,off+i*8)
        methods.append((types[cls],ss[name],protos[proto]))
    return types,methods

def target_offsets(data,types,methods):
    n,off=u32(data,96),u32(data,100); found={}
    for i in range(n):
        p=off+i*32; cls=u32(data,p); cd=u32(data,p+24)
        if types[cls]!="Lcom/holomod/MenuHost;" or not cd: continue
        pos=cd; sf,pos=leb(data,pos); inf,pos=leb(data,pos)
        direct,pos=leb(data,pos); virtual,pos=leb(data,pos)
        for _ in range(sf+inf):
            _,pos=leb(data,pos); _,pos=leb(data,pos)
        for count in (direct,virtual):
            idx=0
            for _ in range(count):
                diff,pos=leb(data,pos); idx+=diff
                _,pos=leb(data,pos); code,pos=leb(data,pos)
                owner,name,_sig=methods[idx]
                if owner=="Lcom/holomod/MenuHost;" and name in {"l0","l5","r5","s5"}:
                    if not code: raise ValueError(name+" has no code item")
                    found[name]=code
    if set(found)!={"l0","l5","r5","s5"}:
        raise ValueError("Target methods not found: "+repr(found))
    return found

def patch_one(data,name,off,empty_idx):
    regs,ins,outs,tries,debug,units=struct.unpack_from("<HHHHII",data,off)
    if units<1: raise ValueError(name+" has empty code")
    start=off+16
    data[start:start+units*2]=b"\x00\x00"*units
    if name in ("l0","l5"):
        struct.pack_into("<H",data,start,0x000e) # return-void
    else:
        if regs<1 or empty_idx>0xffff: raise ValueError("cannot emit empty string return")
        struct.pack_into("<HHH",data,start,0x001a,empty_idx,0x0011) # const-string v0,""; return-object v0
    return {"method":name,"insns":units,"try_blocks":tries}

def main(path):
    data=bytearray(path.read_bytes())
    if data[:4]!=b"dex\n" or u32(data,32)!=len(data):
        raise ValueError("invalid DEX file")
    ss=strings(data)
    try: empty=ss.index("")
    except ValueError: raise ValueError("DEX empty string not found")
    types,methods=method_tables(data,ss)
    offsets=target_offsets(data,types,methods)
    report=[patch_one(data,n,o,empty) for n,o in offsets.items()]
    data[12:32]=hashlib.sha1(data[32:]).digest()
    put_u32(data,8,zlib.adler32(data[12:])&0xffffffff)
    path.write_bytes(data)
    check=path.read_bytes()
    if check[12:32]!=hashlib.sha1(check[32:]).digest() or u32(check,8)!=(zlib.adler32(check[12:])&0xffffffff):
        raise ValueError("DEX integrity check failed")
    print("Patched methods:",", ".join(x["method"] for x in report))
    print("SHA256:",hashlib.sha256(check).hexdigest())

if __name__=="__main__":
    if len(sys.argv)!=2: raise SystemExit("Usage: patch_privacy.py <menu.dex>")
    main(Path(sys.argv[1]))
