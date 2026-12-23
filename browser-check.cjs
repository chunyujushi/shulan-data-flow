const {chromium}=require('playwright');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,ignoreDefaultArgs:['--hide-scrollbars'],args:['--disable-features=OverlayScrollbar']})
 try{
 const p=await browser.newPage({viewport:{width:1440,height:960}})
 p.on('pageerror',e=>console.error('PAGE',e.message))
 p.on('response',r=>{if(r.status()>=400)console.error(r.url(),r.status())})
 await p.goto('http://127.0.0.1:3000')
 const start=p.getByRole('button',{name:'进入工作台'})
 await start.waitFor()
 await p.waitForSelector('.stats',{state:'attached',timeout:1000})
 const widthBefore=await p.locator('main').evaluate(el=>el.clientWidth)
 await start.click()
 await p.locator('.welcome').waitFor({state:'detached',timeout:2000})
 await p.waitForSelector('.shell:not([inert])')
 const widthAfter=await p.locator('main').evaluate(el=>el.clientWidth)
 require('node:assert/strict').equal(widthAfter,widthBefore,'Work area resized during welcome transition')
 await p.waitForSelector('canvas',{timeout:15000})
 await p.waitForTimeout(1100)
 await p.screenshot({path:'workspace.png'})
 for(let i=1;i<10;i++){
 await p.locator('aside button').nth(i).click()
 await p.waitForTimeout(350)
 console.log(await p.locator('h1').textContent())
 if(i===3){
 await p.getByText('运行分析',{exact:true}).click()
 const widthAfter=await p.locator('main').evaluate(el=>el.clientWidth)
 require('node:assert/strict').equal(widthAfter,widthBefore,'Work area resized during welcome transition')
 await p.waitForSelector('canvas',{timeout:25000})
 console.log(await p.locator('article p').first().innerText())
 }
 if(i===6)await p.getByText(/返\s*回/).first().click()
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
