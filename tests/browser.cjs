const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright-core');
const http=require('http'),fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve('data/browser');
const server=http.createServer((req,res)=>{let file=path.join(root,decodeURIComponent(new URL(req.url,'http://localhost').pathname));if(!file.startsWith(root+path.sep)){res.writeHead(403).end();return;}if(fs.existsSync(file)&&fs.statSync(file).isDirectory())file=path.join(file,'index.html');try{const type={'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml','.json':'application/json'}[path.extname(file)]||'application/octet-stream';res.writeHead(200,{'Content-Type':type});res.end(fs.readFileSync(file));}catch{res.writeHead(404).end();}});
(async()=>{if(process.env.BROWSER_OFFLINE!=='1')await new Promise((resolve,reject)=>server.listen(0,'127.0.0.1',resolve).on('error',reject));let browser;try{
 browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 const base=process.env.BROWSER_OFFLINE==='1'?'https://notes.test/notes-to-post/':`http://127.0.0.1:${server.address().port}/notes-to-post/`;
 async function routes(context){if(process.env.BROWSER_OFFLINE!=='1')return;await context.route('https://notes.test/**',async route=>{let file=path.join(root,new URL(route.request().url()).pathname);if(fs.existsSync(file)&&fs.statSync(file).isDirectory())file=path.join(file,'index.html');const type={'.html':'text/html','.css':'text/css','.js':'application/javascript','.svg':'image/svg+xml'}[path.extname(file)]||'application/octet-stream';await route.fulfill({status:fs.existsSync(file)?200:404,contentType:type,body:fs.existsSync(file)?fs.readFileSync(file):'Missing'});});}
 let checks=0;
 for(const [name,width,height] of [['phone',390,844],['tablet',768,1024],['desktop',1440,1000]]){
  const context=await browser.newContext({viewport:{width,height},colorScheme:'light'});await routes(context);const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});page.on('response',r=>{if(r.status()>=400)errors.push(`${r.status()} ${r.url()}`);});
  await page.goto(base);await page.waitForLoadState('networkidle');assert.equal(await page.locator('.entry').count(),2);checks++;
  await page.locator('#search').fill('reflection');assert.equal(await page.locator('.entry:visible').count(),1);checks++;
  await page.locator('#search').fill('nonexistent');assert(await page.locator('#no-results').isVisible());checks++;
  await page.locator('#search').fill('');await page.screenshot({path:`data/${name}-home-light.png`,fullPage:true});
  await page.locator('.entry h3 a').first().click();await page.waitForLoadState('networkidle');assert(await page.locator('.diagram img').evaluate(img=>img.complete&&img.naturalWidth>0));checks++;
  assert(await page.locator('.math svg').count()===2);checks++;
  const fits=await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);assert(fits,`${name} overflow`);checks++;
  await page.screenshot({path:`data/${name}-post-light.png`,fullPage:true});
  await page.locator('#theme').click();assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');await page.reload();assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');checks++;
  await page.screenshot({path:`data/${name}-post-dark.png`,fullPage:true});await page.locator('.back').click();assert.equal(new URL(page.url()).pathname,'/notes-to-post/');checks++;
  assert.deepEqual(errors,[]);checks++;await context.close();
 }
 const context=await browser.newContext({colorScheme:'dark'});await routes(context);const page=await context.newPage();await page.goto(base);const bg=await page.evaluate(()=>getComputedStyle(document.documentElement).backgroundColor);assert.equal(bg,'rgb(28, 33, 30)');checks++;await context.close();
 console.log(`${checks} browser assertions passed; screenshots in data/`);
}finally{await browser?.close();server.close();}})().catch(error=>{console.error(error);server.close();process.exitCode=1;});
