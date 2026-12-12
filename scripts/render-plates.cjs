// Frame the same model as the live cover in an offline studio.
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright')
const fs=require('node:fs'), path=require('node:path')
const project=path.resolve(process.argv[2]||'.')
const output=path.resolve(process.argv[3]||'renders')
fs.mkdirSync(output,{recursive:true})
const names={"ash": "ash-veil.webp", "argent": "argent-moult.webp", "profile": "argent-study.webp", "cinder": "cinder-bloom.webp", "optic": "witness-optic.webp"}
const shots={
 ash:     {size:[1586,1300],angle:17, e:.09, d:1.14, y:.095, x:0, zoom:.84, set:0,wet:false},
 argent:  {size:[1920,1240],angle:36, e:.099,d:5.87, y:-.637,zoom:1.02,set:1,full:true},
 profile: {size:[1586,1300],angle:36,e:.086, d:5.87,y:-.280,zoom:1.50,set:1,full:true},
 cinder:  {size:[1586,1300],angle:-47,e:.064,d:1.116,y:.110,x:.003,zoom:1.055,set:2,wet:true},
 optic:   {size:[1110,1480],angle:-17,e:.056,d:1.08,y:.17,x:.033,zoom:1.38,set:3,wet:true}
}
const boot=`
      window.takePlate=opts=>{
        const {d,y,x=0,angle,e,zoom,set,wet,full=false}=opts
        window.plateSet=set
        const a=angle*Math.PI/180
        fullScale=1
        applyPreset(set===2?'sunset':'afternoon',wet?'rain':'clear',true)
        setCameraView([x+d*Math.sin(a),y+d*e,d*Math.cos(a)],[x,y,0],full,true)
        camera.zoom=zoom
        camera.updateProjectionMatrix()
        optical.plateSet.value=set
        sceneSeconds=2.6
        invalidateStill()
      };
      animate();`
const studio=`
        if(window.plateSet!=null){
          const n=window.plateSet,red=n===2,ruby=n>=2;
          for(const l of [rainLines,leafInst,motePoints,snow.flakes])l.visible=false;
          const tune=(light,color,power,at)=>{
            light.color.set(color);light.intensity=power;light.position.set(...at);
          };
          tune(keyLight,red?0xffdcc7:0xf6fbff,red?2.85:4.4,red?[-1.85,1.42,.5]:[1.35,1.75,1.45]);
          tune(rimLight,ruby?0xff2511:0xcce6ff,ruby?6:6.2,ruby?[1.15,.4,-.9]:[-1.4,.62,-1.15]);
          tune(fillLight,red?0xfc371c:0xc6def5,red?2.5:1.03,[-.15,.16,1.5]);
          if(modelRefs.visorMat)modelRefs.visorMat.emissiveIntensity=(n===1?4:2.55);
          bloomPass.strength=red?.045:.18; optical.toneMappingExposure.value=[1.21,1.17,.98,1.12][n];
        }`
const bg=`
              vec2 uvS=gl_FragCoord.xy / plateSize;
              vec2 p=uvS-.5;
              float q=length((p-vec2(.05,.09))*vec2(.93,1.));
              float studioFog=.06*(c1-.5)+.036*(c2-.5);
              vec3 cloud=mix(vec3(.26,.30,.34),vec3(.85,.95,1.04),smoothstep(0.,.71,uvS.x*.35+uvS.y*.62+studioFog));
              col=cloud*mix(.65,1.1,1.-smoothstep(.02,.71,q));
              if(plateSet<.5)col=mix(vec3(.112,.128,.148),vec3(.61,.65,.66),smoothstep(.0,.91,uvS.x*.46+.65*(1.-uvS.y)+studioFog));
              if(plateSet>1.5) {
                float hot=exp(-length((uvS-vec2(.94,.43))*vec2(3.95,2.8)));
                col=vec3(.003,.002,.002)+vec3(.107,.008,.002)*hot;
              }
              if(plateSet>2.5)col=vec3(.019,.03,.048)*(.52+.9*uvS.x);
              gl_FragColor=vec4(col,1.0);`
const look=`
            if(plateSet<1.5){
              float steel=dot(color,vec3(.2126,.7152,.0722));
              vec3 gray=steel*vec3(.991,1.,1.013);
              color=mix(color,gray,.47*(1.-smoothstep(.06,.24,color.r-color.g)));
              color=pow(color,vec3(.964));
            }else if(plateSet<2.5){
              float fire=smoothstep(.05,.96,vUv.x);
              float value=dot(color,vec3(.33,.47,.2));
              color=mix(color,color*vec3(1.20,.65,.51),.36+fire*.51);
              color+=vec3(.098,.004,.001)*smoothstep(.00,.47,value)*fire;
              color+=vec3(.028,.002,.0)*pow(max(0.,1.-vUv.y),2.);
            }
            color*=clamp(1.-dot(dv,dv)*.32,.82,1.);`
function stage(src){
 function sub(a,b){if(!src.includes(a))throw Error('Missing hook '+a);src=src.replace(a,b)}
 sub('</head>','<style>body{margin:0!important;overflow:hidden!important}#cover,#viewport-wrap,#gl-canvas{height:100vh!important;min-height:0!important;width:100vw!important;opacity:1!important;visibility:visible!important;position:fixed!important;inset:0!important;z-index:50000!important;transition:none!important}#cover *:not(#viewport-wrap,#gl-canvas),#cover:before,#cover:after,#viewport-wrap:after,#viewport-wrap:before{visibility:hidden!important;opacity:0!important}</style></head>')
 sub('      animate();\n    })();',boot+'\n    })();')
 sub('const fullWet=1-.64*optical.frameMix.value.x;',studio+'\n        const fullWet=1-.64*optical.frameMix.value.x;')
 sub('const optical = {','const optical = {plateSet:{value:0},')
 sub('uniform vec4 frameMix;', 'uniform vec4 frameMix;uniform float plateSet;')
 sub('const skyUniforms = {','const skyUniforms = {plateSet:optical.plateSet,plateSize:gtaoRawMat.uniforms.uResolution,')
 sub('uniform vec3 uLeft, uMid,','uniform float plateSet;uniform vec2 plateSize;uniform vec3 uLeft, uMid,')
 sub('gl_FragColor = vec4(col, 1.0);',bg)
 sub('color*=clamp(1.-dot(dv,dv)*.273,.82,1.);',look)
 sub('vec3 hdr=sampleScene(vUv);float clearGlass=1.;','vec3 hdr=texture2D(sceneTex,vUv).rgb;float clearGlass=1.;')
 sub('if(b.z<=.0||b.w<=.0) continue;', 'continue;')
 sub('projectStudy(px,color);','')
 sub('glassShower(px,color);','')
 sub('veil*(1.-.76*night-.48*sunset)', 'veil*.42*(1.-.76*night-.48*sunset)')
 sub('const motionDt=reduced.matches?0:dt;', 'const motionDt=0.;')
 return src
}
async function run(){
 const html=stage(fs.readFileSync(path.join(project,'index.html'),'utf8').replace(/\r\n/g,'\n'))
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--enable-unsafe-swiftshader','--enable-gpu','--ignore-gpu-blocklist']})
 try{
  const page=await browser.newPage({viewport:{width:880,height:720}})
  const errors=[]
  page.on('pageerror',err=>{errors.push(err.message);console.error(err.message.slice(0,350))})
  page.on('console',m=>{if(m.type()==='error'){errors.push(m.text());console.error(m.text().slice(0,760))}})
  await page.route('**/*',r=>{
    const u=new URL(r.request().url())
    if(u.origin!=='http://localhost:8779')return r.abort()
    if(u.pathname==='/')return r.fulfill({contentType:'text/html;charset=utf-8',body:html})
    const f=path.resolve(project,'.'+u.pathname)
    if(!f.startsWith(project+path.sep)||!fs.existsSync(f))return r.abort()
    return r.fulfill({path:f})
  })
  await page.goto('http://localhost:8779/?weather=clear',{waitUntil:'domcontentloaded'})
  await page.waitForSelector('.scene-ready',{timeout:18000})
  const cdp=await page.context().newCDPSession(page)
  for (const [name,o] of Object.entries(shots)){
   if(process.argv.length>4&&!process.argv.slice(4).includes(name))continue
   const [width,height]=o.size
   await page.setViewportSize({width,height})
   await page.waitForTimeout(230)
   await page.evaluate(o=>window.takePlate(o),o)
   await page.waitForTimeout(280)
   const ok=await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>{let c=document.querySelector('#gl-canvas');r([c.width,c.height,c.getContext('webgl2').getError()])}))))
   if(ok[0]!==width||ok[1]!==height||ok[2]!==0||errors.length)throw Error('Render failed '+ok+' '+errors.join('').slice(0,480))
   const result=await cdp.send('Page.captureScreenshot',{format:'webp',quality:97})
   const data=Buffer.from(result.data,'base64')
   fs.writeFileSync(path.join(output,names[name]),data)
   console.log(name,ok,data.length)
  }
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
