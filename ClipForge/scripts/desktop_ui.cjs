// A fresh temporary browser profile drives only the QA desktop instance's production loopback UI.
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const base=path.join(process.env.LOCALAPPDATA,"ClipForge-Sumit");
const {chromium}=require(path.join(base,"samples/phase3/browser/node_modules/playwright-core"));
const home=path.join(base,"QA Desktop टेस्ट");
const svc=JSON.parse(fs.readFileSync(path.join(home,"desktop-service.json")));
const origin="http://127.0.0.1:"+svc.ui,api="http://127.0.0.1:"+svc.api+"/api";
const file=s=>path.join(home,s);
(async()=>{
 const st=await (await fetch(api+"/studio/status")).json();
 assert(st.preferences.output.includes("QA Desktop"));
 const browser=await chromium.launch({channel:"chrome",headless:true});
 const errors=[];
 try{
  const context=await browser.newContext({viewport:{width:1366,height:768}});
  const page=await context.newPage();
  page.setDefaultTimeout(20000);
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,160))});
  await page.goto(origin,{waitUntil:"networkidle"});
  const recommended=page.getByText("Use Recommended Settings");
  if(await recommended.count())await recommended.click();
  await page.getByRole("dialog").waitFor({state:"hidden"});
  const shot=name=>page.screenshot({path:file(name+".png")});
  if(process.argv.includes("generate")||process.argv.includes("retry")){
   if(process.argv.includes("retry")){
    await page.goto(origin+"/results/"+fs.readFileSync(file("live-id.txt"),"utf8"));
    await page.getByRole("button",{name:"Retry job"}).click();
    await page.waitForURL(u=>u.pathname.startsWith("/results/")&&!u.pathname.endsWith(fs.readFileSync(file("live-id.txt"),"utf8")));
   }else{
   const input=page.getByPlaceholder("Paste a YouTube video link...");
   await input.fill("https://example.invalid/watch?v=123");
   assert(await page.getByRole("button",{name:"Generate Clips"}).isDisabled());
   await input.fill("https://youtu.be/GsYvgIVEROU?t=1");
   const btn=page.getByRole("button",{name:process.argv.includes("again")?"Generate again":"Generate Clips",exact:true});
   await btn.click();
   await page.waitForURL(/results\/[a-z0-9]+/);
   }
   const rid=page.url().split("/").pop();
   fs.writeFileSync(file("completed-id.txt"),rid);console.log("job",rid);
   await page.getByRole("progressbar").waitFor({timeout:30000});
   await shot("processing");
   await page.reload();
   await page.getByText("Download All",{exact:true}).first().waitFor({timeout:360000});
   await shot("results");
   const video=page.locator("video").first();
   await video.evaluate(async el=>{el.muted=true;await el.play()});
   await page.waitForFunction(()=>document.querySelector("video")?.currentTime>1.2);
   await video.evaluate(el=>el.pause());
   for(const name of ["Download MP4","Download All"]){
    const [download]=await Promise.all([page.waitForEvent("download"),page.getByText(name,{exact:true}).first().click()]);
    assert(!await download.failure());console.log(download.suggestedFilename(),fs.statSync(await download.path()).size);
   }
  }
  for(const [w,h,scale] of [[1366,768,1],[1536,864,1.25],[1920,1080,1.5],[2560,1440,1]]){
   const p=await browser.newPage({viewport:{width:Math.round(w/scale),height:Math.round(h/scale)},deviceScaleFactor:scale});
   await p.goto(origin,{waitUntil:"networkidle"});
   for(const title of ["Quick Clip","Automatic Agent","My Clips","Projects","History","Settings"]){
    await p.locator("nav").getByText(title,{exact:true}).click();
    await p.waitForFunction(t=>document.querySelector(".sc-top strong")?.textContent===t,title);
    await p.waitForLoadState("networkidle");
    const overflow=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    assert(overflow<=1,title+" overflow "+overflow);
    if(["Quick Clip","Automatic Agent","Settings"].includes(title))await p.screenshot({path:file(title+w+".png")});
   }
   console.log(w,h,scale,"navigation and width passed");
   await p.close();
  }
 }finally{console.log("errors",errors);await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
