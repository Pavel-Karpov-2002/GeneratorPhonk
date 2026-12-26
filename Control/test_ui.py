from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='msedge',headless=True)
 p=b.new_page(viewport={'width':1180,'height':940})
 p.on('pageerror',lambda e: print(e))
 for path,selector in [('/','#links a'),('/video','#jobs article'),('/control','#jobs article')]:
  p.goto('http://127.0.0.1:51873'+path,wait_until='domcontentloaded')
  p.wait_for_selector(selector,timeout=14000)
  print(path,p.title())
  if path=='/video':
   print(p.locator('#input').input_value())
  if path=='/control':
   p.screenshot(path='Control/preview.png')
   p.select_option('[name=engine]','local')
   p.fill('[name=length]','15')
   p.fill('[name=title]','Stereo Test')
   p.select_option('[name=aspect]','off')
   p.click('#go')
   p.wait_for_selector('#jobs article:has-text("Stereo Test")')
  p.set_viewport_size({'width':390,'height':844})
  print(p.evaluate('document.body.scrollWidth'))
  p.set_viewport_size({'width':1180,'height':940})
 b.close()

