const sharp=require('../frontend/node_modules/sharp'),fs=require('fs');
process.chdir(__dirname);
(async()=>{
 const sizes=[16,32,48,64,128,256,512], table=Buffer.alloc(102), frames=[];
 table.writeUInt16LE(1,2); table.writeUInt16LE(6,4);
 let offset=table.length;
 for(const [i,size] of sizes.entries()){
  const frame=await sharp('mark.svg',{density:216}).resize(size).png().toBuffer();
  fs.writeFileSync('mark-'+size+'.png',frame);
  if(size>256)break;
  const p=6+i*16;
  table[p]=table[p+1]=size%256;table.writeUInt16LE(1,p+4);table.writeUInt16LE(32,p+6);
  table.writeUInt32LE(frame.length,p+8);table.writeUInt32LE(offset,p+12);
  frames.push(frame);offset+=frame.length;
 }
 fs.writeFileSync('ClipScout.ico', Buffer.concat([table,...frames]));
 fs.copyFileSync('mark.svg','../frontend/public/clipscout.svg');
})();
