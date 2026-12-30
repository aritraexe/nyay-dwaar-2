const pw = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const host = process.argv[2]
assert.match(host,/^127\.0\.0\.1:\d+$/)
const base = 'http://'+host
const engines=process.argv.slice(3)
async function run(engine) {
  const browser = await pw[engine].launch(engine==='chromium' && fs.existsSync('/usr/bin/chromium')?{executablePath:'/usr/bin/chromium'}:{})
  const errors=[], findings=[]
  console.log(engine, browser.version())
  try{
    const p=await browser.newPage({reducedMotion:'reduce'})
    p.setDefaultTimeout(8000)
    p.on("pageerror",e=>errors.push(e.message))
    p.on("response",r=>{if(r.status()>=400)errors.push(r.status()+' '+r.url())})
    if(engine==='chromium') await p.addInitScript(()=>{
      window.perf={cls:0}
      new PerformanceObserver(list=>list.getEntries().forEach(e=>window.perf.lcp=e.startTime)).observe({type:'largest-contentful-paint',buffered:true})
      new PerformanceObserver(list=>list.getEntries().forEach(e=>{if(!e.hadRecentInput)window.perf.cls+=e.value})).observe({type:'layout-shift',buffered:true})
      new PerformanceObserver(list=>list.getEntries().forEach(e=>{if(e.interactionId)window.perf.interaction=Math.max(e.duration,window.perf.interaction||0)})).observe({type:'event',buffered:true,durationThreshold:16})
    })
    async function visit(url,w=1366){
      await p.setViewportSize({width:w,height:900})
      const res=await p.goto(base+url)
      assert.equal(res.status(),200,url)
      await p.evaluate(()=>document.fonts.ready)
      const overflow=await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth)
      if(overflow>1)errors.push('overflow '+url+' '+w+' '+overflow)
      assert.equal(await p.locator("h1").count(),1,url)
    }
    async function axe(){
      await p.evaluate(require("axe-core").source)
      const issues=await p.evaluate(async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}})).violations.map(v=>[v.id,v.nodes.slice(0,4).map(n=>n.target.join(" "))]))
      if(issues.length)findings.push([p.url(),issues])
    }
    for (const w of [1366,320,375,390,768,1024,1280,1920]){
      await visit('/',w)
      if ([1366,390].includes(w)){
        await p.waitForTimeout(400)
        await p.click('.searchopen')
        await p.keyboard.press('Escape')
        await p.waitForTimeout(170)
        if(engine==='chromium')console.log(w,await p.evaluate(()=>window.perf))
        if(engine==='chromium')await axe()
      }
    }
    for (const path of ['/hi/','/pa/','/contact/','/consultation/','/services/','/services/civil-law-services/','/knowledge/','/faq/','/advocates/','/careers/','/admin/login/']){
      for(const w of [320,1280])await visit(path,w)
      if(engine==='chromium')await axe()
    }
    await visit('/',375)
    await p.click('.hamburger')
    await p.click('#mainnav a[href="/services/"]')
    await p.fill('input[name=q]','civil')
    await p.click('.filters button')
    await p.click('a[href="/services/civil-law-services/"]')
    await p.click('.prose summary')
    await p.click('.aside .textlink')
    const fill=async form=>{
      await form.locator('[name="name"]').fill("QA sample")
      await form.locator('[name="email"]').fill("browser@example.invalid")
      await form.locator('[name="consent"]').check()
    }
    let form=p.locator('.paper').first()
    assert(await form.locator('select[name=service]').inputValue())
    await fill(form)
    await form.locator('textarea').fill('Test question')
    await form.locator('button').click()
    await p.waitForURL('**/receipt/')
    assert.match(await p.innerText('main'),/ND-[0-9A-F]{12}/)
    await visit('/consultation/',390)
    await form.locator('[name=service]').selectOption({index:1})
    await form.locator('[name=slot]').selectOption({index:1})
    await fill(form)
    await form.locator('button').click()
    await p.waitForURL("**/manage/")
    assert.match(await p.innerText("main"),/Confirmed/)
    await p.click("details:has(button[value=move]) summary")
    await p.click("button[value=move]")
    await p.click("details:has(button[value=cancel]) summary")
    await p.click("button[value=cancel]")
    await p.getByText("Cancelled",{exact:true}).waitFor()
    await visit('/admin/login/')
    await p.fill('#id_username','browser-test')
    await p.fill('#id_password',process.env.QA_PASSWORD)
    await p.click('#login-form input[type=submit]')
    await p.waitForURL("**/admin/")
    for(const url of ['/admin/','/admin/desk/entry/','/admin/desk/entry/1/change/','/admin/calendar/','/admin/reports/']){
      await visit(url,390)
      await visit(url)
      if(engine==='chromium')await axe()
    }
    await visit('/admin/desk/entry/1/change/')
    await p.fill('#id_summary','Updated through the practice desk.')
    await p.click('[name="_save"]')
    await visit('/')
    await p.getByText("Updated through the practice desk.").waitFor()
    await p.click('.language summary')
    await p.click('.language a[lang="hi"]')
    await p.waitForURL("**/hi/")
    await p.click('.theme')
    assert.equal(await p.locator('html').getAttribute('data-theme'),'dark')
    console.log('axe',JSON.stringify(findings),'errors',JSON.stringify(errors))
    assert.equal(errors.length,0)
    assert.equal(findings.length,0)
  } finally {await browser.close()}
}
(async()=>{for(const e of engines.length?engines:['chromium','firefox']) await run(e)})().catch(e=>{console.error(e);process.exitCode=1})
