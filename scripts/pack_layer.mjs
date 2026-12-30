// Packs a folder of map tiles (<z>/<x>_<y>.png or .webp) into a few encrypted files in site/extra/, for a layer that only a private link opens.
// node scripts/pack_layer.mjs <folder> <file with the code> [credit line]      The code file is made if it is missing; it must never go into git.
import {createCipheriv,createHash,randomBytes} from 'node:crypto';
import fs from 'node:fs';
const [dir,codeFile,credit='']=process.argv.slice(2),out='site/extra';
if(!fs.existsSync(codeFile))fs.writeFileSync(codeFile,randomBytes(16).toString('base64url')+'\n',{mode:0o600});
const key=Buffer.from(fs.readFileSync(codeFile,'utf8').trim(),'base64url');if(key.length!==16)throw new Error('the code is not 16 bytes');
const packs=new Map();
for(const z of fs.readdirSync(dir).filter(d=>/^\d+$/.test(d)).map(Number))for(const f of fs.readdirSync(`${dir}/${z}`).sort()){
  const [x,y]=f.split('.')[0].split('_').map(Number),name=z<14?'0':(x>>(z-12))+'_'+(y>>(z-12));      // one file for the far zooms, one per zoom-12 tile for the near ones
  if(!packs.has(name))packs.set(name,[]);packs.get(name).push([`${z}_${x}_${y}`,fs.readFileSync(`${dir}/${z}/${f}`)]);
}
fs.rmSync(out,{recursive:true,force:true});fs.mkdirSync(out);let total=0;
for(const [name,list] of packs){
  const at={};let n=0;for(const [k,b] of list){at[k]=[n,b.length];n+=b.length;}
  const head=Buffer.from(JSON.stringify({credit,at})),size=Buffer.alloc(4);size.writeUInt32BE(head.length);
  const plain=Buffer.concat([size,head,...list.map(q=>q[1])]),iv=createHash('sha256').update(key).update(plain).digest().subarray(0,12);      // same content, same file, so an unchanged pack is not downloaded again
  const c=createCipheriv('aes-128-gcm',key,iv),body=Buffer.concat([iv,c.update(plain),c.final(),c.getAuthTag()]);fs.writeFileSync(`${out}/${name}.bin`,body);total+=body.length;
}
console.log(packs.size,'files,',(total/1e6).toFixed(1),'MB in',out);
