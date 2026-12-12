// Ash Veil. Coordinates are in metres, right-handed, up Y and forward Z.
(function () {
  'use strict';
  window.ExuviaTailor = function(THREE, torso, floor, atmosphere, neck) {
    const {sin,cos,abs,PI,pow,sqrt,exp}=Math;
    const TAU=2*PI, V=THREE.Vector3, {lerp,smoothstep,clamp}=THREE.MathUtils;
    const sat=(a,b,v)=>smoothstep(v,a,b);
    const pieces=new THREE.Group();
    pieces.name='Ash Veil full figure';
    const palette={
      shell:[0x181e25,.68,.29,.78],
      edge:[0x515d6b,.60,.30,.81],
      dark:[0x161b22,.63,.315,.85],
      joint:[0x283340,.68,.296,.74],
      gap:[0x080c10,.19,.68,.39],
      steel:[0x697480,.79,.335,.66],
      leather:[0x272b31,.10,.71,.44],
      rubber:[0x131922,.12,.74,.35]
    };
    const paints=new Map();
    function mat(key){
      if(key&&key.isMaterial)return key;
      if(paints.has(key))return paints.get(key);
      const [color,metalness,roughness,envMapIntensity]=palette[key]||palette.shell;
      const m=new THREE.MeshStandardMaterial({color,metalness,roughness,envMapIntensity,side:THREE.DoubleSide});
      m.name='Armor '+key;
      m.customProgramCacheKey=()=> 'tempered-shell-v1';
      m.onBeforeCompile=shader=>{
        shader.uniforms.nightLevel=atmosphere.uTwilight;
        shader.uniforms.overcast=atmosphere.uOvercast;
        shader.fragmentShader='uniform float nightLevel, overcast;\n'+shader.fragmentShader.replace('#include <opaque_fragment>', ''+
        `
          float side=max(0.,1.-abs(dot(normal,normalize(vViewPosition))));
          float soft=pow(max(0.,1.-abs(normal.x*.82+normal.y*.18)),4.);
          float plinth=1.-smoothstep(.02,.97,abs(normal.y));
          vec3 cool=mix(vec3(.78,.9,1.),vec3(.18,.45,1.),nightLevel);
          vec3 fill=mix(vec3(1.,.85,.73),cool,max(overcast,nightLevel));
          float shade=.49+.36*plinth+.18*soft;
          float plate=clamp(length(diffuseColor.rgb)*81.,.09,1.);
          float scuff=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711,.00584))));
          // Frosted vertical softboxes and the low card under the chest.
          vec3 key=normalize(vec3(-.46,.18,.88));
          vec3 low=normalize(vec3(-.18,-.52,.84));
          float gloss=pow(max(0.,dot(normal,key)),43.)*.091;
          gloss+=pow(max(0.,dot(normal,low)),34.)*.064;
          gloss+=pow(max(0.,dot(normal,normalize(vec3(.62,.24,.76)))),54.)*.030;
          float bars=exp(-pow(abs(normal.x-.58)*13.,2.))+.9*exp(-pow(abs(normal.x+.68)*15.,2.));
          float panel=bars*(.22+.78*max(0.,normal.z))*.048;
          float edgeStrip=exp(-pow(abs(abs(normal.x)-.86)*27.,2.));
          gloss+=.082*edgeStrip*smoothstep(.07,.32,normal.z);
          outgoingLight=outgoingLight/(1.+outgoingLight*1.6);
          outgoingLight+=plate*fill*(gloss+panel)*mix(1.,.42,nightLevel)*(.24+1.04*metalnessFactor);
          outgoingLight*=mix(vec3(.79,.82,.81),vec3(.58,.67,.84),nightLevel);
          outgoingLight+=fill*plate*shade*(.0048+.02*side*side)*mix(1.,.56,nightLevel);
          float strip=pow(max(0.,dot(normal,normalize(vec3(-.38,.06,.91)))),113.);
          float slot=exp(-pow(abs(normal.x+.46)*31.,2.));
          vec3 sheen=fill*(.117*strip+.086*slot*max(0.,normal.z))*plate;
          outgoingLight+=sheen*(.30+.65*metalnessFactor)*mix(1.,.65,nightLevel);
          outgoingLight*=.885+.23*scuff;
          #include <opaque_fragment>
        `);
      };
      paints.set(key,m);return m;
    }
    function add(name,geo,key){
      const mesh=new THREE.Mesh(geo,mat(key));mesh.name=name;
      pieces.add(mesh);return mesh;
    }
    function grid(name,key,nu,nv,point,flip=false){
      const pts=[],uv=[],ix=[];
      for(let j=0;j<=nv;j++)for(let i=0;i<=nu;i++){
        const v=j/nv,u=i/nu,p=point(u,v);
        if(p.isVector3)pts.push(p.x,p.y,p.z);else pts.push(...p);
        uv.push(u,v);
        const a=j*(nu+1)+i,b=a+nu+1;
        if(i<nu&&j<nv){
          if(flip)ix.push(a,b,a+1,a+1,b,b+1);
          else ix.push(a,a+1,b,a+1,b+1,b);
        }
      }
      const g=new THREE.BufferGeometry();
      g.setIndex(ix);
      g.setAttribute('position',new THREE.Float32BufferAttribute(pts,3));
      g.setAttribute('uv',new THREE.Float32BufferAttribute(uv,2));
      g.computeVertexNormals();
      return add(name,g,key);
    }
    // Interpolate all station coordinates with the same continuous tangent.
    function sample(rows,t){
      const q=clamp(t,0,1)*(rows.length-1);
      const i=Math.min(rows.length-2,Math.floor(q)),f=q-i;
      const a=rows[Math.max(0,i-1)],b=rows[i],c=rows[i+1],d=rows[Math.min(i+2,rows.length-1)];
      return b.map((x,k)=>x+.5*f*(c[k]-a[k]+f*(2*a[k]-5*x+4*c[k]-d[k]+f*(3*(x-c[k])+d[k]-a[k]))));
    }
    function loft(name,key,rows,segments=40){
      const n=2*(rows.length-1);
      const rings=Array.from({length:n+1},(_,i)=>sample(rows,i/n));
      const mesh=grid(name,key,segments,n+2,(u,v)=>{
        const j=Math.round(v*(n+2)),cap=j===0||j===n+2;
        const [y,cx,cz,rx,rz]=rings[clamp(j-1,0,n)];
        return [cx+(cap?0:rx*sin(u*TAU)),y,cz+(cap?0:rz*cos(u*TAU))];
      });
      return mesh;
    }
    const vec=p=>p.isVector3?p.clone():new V(...p);
    function pipe(name,key,pts,radius,closed=false){
      const curve=new THREE.CatmullRomCurve3(pts.map(vec),closed,'centripetal');
      return add(name,new THREE.TubeGeometry(curve,Math.max(5,pts.length*2),radius,6,closed),key);
    }
    function ball(name,key,ctr,r){
      const m=add(name,new THREE.SphereGeometry(1,16,10),key);m.scale.set(...r);m.position.copy(vec(ctr));return m;
    }
    function box(name,key,ctr,dims){
      const m=add(name,new THREE.BoxGeometry(...dims),key);m.position.copy(vec(ctr));return m;
    }
    function rod(name,key,a,b,r1,r2=r1,segments=24){
      const x=vec(a),y=vec(b);
      const m=add(name,new THREE.CylinderGeometry(r2,r1,x.distanceTo(y),segments),key);
      m.position.lerpVectors(x,y,.5);m.quaternion.setFromUnitVectors(new V(0,1,0),y.sub(x).normalize());return m;
    }
    const kit={add,grid,pipe,loft,ball,box,rod,mat};
    // Pack the articulated parts once for display. The high detail silhouette
    // only needs one draw per finish, including all fingers, pivots and rivets.
    function weldByFinish(group){
      const batches=new Map();group.updateMatrixWorld(true);
      group.traverse(o=>{
        if(!o.isMesh)return;
        const m=o.material;
        if(!batches.has(m))batches.set(m,{p:[],n:[],uv:[],ids:[]});
        const batch=batches.get(m),g=o.geometry;
        if(!g.attributes.normal)g.computeVertexNormals();
        const offset=batch.p.length/3;
        const {position,normal,uv}=g.attributes,normalM=new THREE.Matrix3().getNormalMatrix(o.matrixWorld),v=new V();
        for(let i=0;i<position.count;i++){
          v.fromBufferAttribute(position,i).applyMatrix4(o.matrixWorld);
          batch.p.push(v.x,v.y,v.z);
          v.fromBufferAttribute(normal,i).applyNormalMatrix(normalM);
          batch.n.push(v.x,v.y,v.z);
          batch.uv.push(uv?uv.getX(i):0,uv?uv.getY(i):0);
        }
        const neg=o.matrixWorld.determinant()<0,idx=g.index;
        for(let i=0;i<(idx?idx.count:position.count);i+=3){
          const a=offset+(idx?idx.getX(i):i),b=offset+(idx?idx.getX(i+1):i+1),c=offset+(idx?idx.getX(i+2):i+2);
          batch.ids.push(a,neg?c:b,neg?b:c);
        }
      });
      for(const [m,{p,n,uv,ids}] of batches){
        const g=new THREE.BufferGeometry();
        g.setAttribute('position',new THREE.Float32BufferAttribute(p,3));
        g.setAttribute('normal',new THREE.Float32BufferAttribute(n,3));
        g.setAttribute('uv',new THREE.Float32BufferAttribute(uv,2));g.setIndex(ids);
        const mesh=new THREE.Mesh(g,m);mesh.name='Figure • '+m.name;torso.add(mesh);
      }
      group.traverse(o=>{if(o.isMesh)o.geometry.dispose()});group.clear();
    }


    // Drape stations from the high neck to the short hem. Each section
    // specifies y, half width, front opening x and z, and depth at the spine.
    // The angular opening grows only below the throat. This keeps the
    // folds running continuously from the collar over the shoulder.
    function drape(long){
      const shortRows=[
        [.133,.147,.002,.126,-.128],
        [.116,.133,.001,.122,-.124],
        [.071,.119,.001,.125,-.125],
        [.040,.119,.001,.120,-.126],
        [.018,.142,.001,.122,-.138],
        [-.002,.204,.001,.128,-.159],
        [-.028,.267,.001,.142,-.175],
        [-.054,.298,.008,.158,-.188],
        [-.092,.315,.118,.169,-.198],
        [-.155,.326,.174,.156,-.205],
        [-.229,.333,.195,.129,-.213],
        [-.315,.342,.214,.109,-.225],
        [-.398,.36,.247,.075,-.236],
        [-.489,.372,.297,.033,-.249],
        [-.581,.372,.325,-.022,-.259],
        [-.665,.38,.324,-.051,-.270],
        [-.763,.38,.356,-.088,-.274],
        [-.842,.372,.326,-.11,-.301]
      ];
      const longRows=[
        [-.472,.117,.114,-.018,-.101],
        [-.557,.153,.150,-.027,-.146],
        [-.657,.182,.178,-.032,-.183],
        [-.747,.207,.202,-.041,-.206],
        [-.865,.237,.231,-.043,-.207],
        [-.996,.263,.257,-.039,-.214],
        [-1.121,.295,.286,-.035,-.236],
        [-1.251,.309,.301,-.032,-.252],
        [-1.389,.32,.311,-.041,-.274],
        [-1.524,.332,.324,-.039,-.29]
      ];
      const rows=long?longRows:shortRows, seg=long?176:624, count=long?32:68;
      const vals=Array.from({length:count+1},(_,j)=>sample(rows,j/count));
      const m=new THREE.MeshStandardMaterial({
        color:long?0x24282e:0x1d232c,metalness:.035,roughness:.87,side:THREE.DoubleSide,envMapIntensity:.42
      });
      m.name=long?'Long woven lining':'Fluted rain mantle';
      m.customProgramCacheKey=()=> 'weave-v1';
      const nearMat=long?null:neck.material;
      const morph={value:0};
      function coatShader(shader){
        shader.uniforms.distanceWeight=morph;
        shader.uniforms.waterTime=atmosphere.uTime;
        shader.uniforms.twilight=atmosphere.uTwilight;shader.uniforms.covered=atmosphere.uOvercast;
        shader.vertexShader='attribute vec3 rib; varying vec3 woven; varying vec3 clothPt; uniform float waterTime, distanceWeight;\n'+shader.vertexShader.replace(
          '#include <begin_vertex>', '#include <begin_vertex>\n woven=rib;clothPt=position;');
        shader.vertexShader=shader.vertexShader.replace('#include <project_vertex>',`
          float fall=smoothstep(.24,1.35,-transformed.y)*distanceWeight;
          float breeze=waterTime*1.34+transformed.y*3.75;
          float wave=sin(breeze+transformed.x*12.)+.39*sin(breeze*1.42-transformed.x*22.);
          transformed.x+=fall*.019*sin(breeze);
          transformed.y+=fall*.0075*wave;
          transformed.z+=fall*.017*wave;
          clothPt=transformed;
          #include <project_vertex>
        `);
        shader.fragmentShader='uniform float distanceWeight; varying vec3 woven; varying vec3 clothPt; uniform float twilight,covered;\n'+shader.fragmentShader.replace('#include <opaque_fragment>',`
          float crest=clamp(woven.x,0.,1.);
          float valley=pow(crest,1.25);
          float grain=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711,.00584))));
          float fabricGraze=pow(max(0.,1.-abs(dot(normal,normalize(vViewPosition)))),2.4);
          float shoulder=exp(-abs(clothPt.y+.044)*13.);
          float leftEdge=smoothstep(.06,.31,-clothPt.x);
          float level=.40+.27*abs(normal.x)+.22*normal.y+.35*shoulder;
          vec3 sky=mix(vec3(.98,.75,.59),vec3(.73,.86,1.),covered);
          sky=mix(sky,vec3(.155,.45,1.)*(.48+1.6*max(0.,normal.x)),twilight);
          vec3 bounced=sky*(level*.024+.011*fabricGraze+.006*leftEdge);
          float broad=pow(max(dot(normal,normalize(vec3(-.49,.15,.85))),0.),9.);
          float silk=pow(max(dot(normal,normalize(vec3(.42,.41,.81))),0.),12.);
          float fiber=pow(abs(normal.x),2.74);
          float ridges=pow(max(dot(normal,normalize(vec3(-.37,.08,.92))),0.),12.);
          float back=mix(.86,1.1,smoothstep(-.08,.155,-clothPt.z));
          vec3 felt=bounced+sky*(.02*broad+.026*silk+.010*fabricGraze+.025*fiber+.008*ridges)*back;
          felt*=.73+smoothstep(.47,1.,-clothPt.y)*.25;
          float drape=smoothstep(.275,.689,-clothPt.y);
          float pile=pow(max(dot(normal,normalize(vec3(.73,.09,.68))),0.),17.);
          felt*=mix(1.,.64+.71*max(normal.x,0.)+.43*max(normal.y,0.),drape);
          felt+=min(baseLight,vec3(.09))*.49;
          felt+=sky*(.022*pile+.012*pow(fabricGraze,1.9))*drape;
          felt+=sky*.008*exp(-abs(clothPt.y+.018)*15.)*max(0.,normal.y);
          felt=mix(felt,felt*(.24+1.13*valley),woven.y);
          felt*=woven.z*(.690+.62*grain);
          if(!gl_FrontFacing)felt=felt*.45+.0046*sky;
          outgoingLight=mix(outgoingLight,felt,distanceWeight);
          #include <opaque_fragment>
        `);
      };
      const shading=[];
      if(long){
        morph.value=1;
        m.onBeforeCompile=shader=>{
          coatShader(shader);
          shader.fragmentShader=shader.fragmentShader.replace('float crest=', 'vec3 baseLight=outgoingLight;float crest=');
        };
      }
      function vertex(u,v,hem=0){
        const [y,rx,split,zf,zb]=long?vals[Math.round(v*count)]:sample(rows,v);
        const half=2*u-1, hand=half<0?-1:1;
        const s=1-abs(half);
        const open=Math.asin(Math.min(.9999,split/rx));
        const a=open+(PI-open)*s, x=sin(a)*hand, z=cos(a);
        const rz=(zf-zb)/(1+cos(open));
        const edge=sat(0,.034,s), top=long?0:1-sat(0,.36,v);
        const down=long?sat(.02,1,v):sat(.39,1,v);
        const waving=long?sat(0,.64,v):sat(.492,.97,v);
        // Bias the suspended folds towards the leeward hip instead of
        // repeating a regular fluted cylinder all the way to the floor.
        const twist=(long?.25:.22)*sin(3.4*v+.62)*waving;
        const theta=hand*(PI-a)+twist+.16*down*sin(4.2*hand*(PI-a)-1.4*v);
        const asym=sin(3.6*theta-.47+v*.9);
        const seam=sin(theta*8.3+v*1.3)+.73*cos(15.4*theta+v*2.7);
        const narrow=sin(theta*21.7-.6+v*.22);
        const fluting=long?0:1-sat(.55,.91,v);
        const curl=TAU*(78*u+.16*sin(u*TAU*8-.3)*v+1.25*down*asym);
        const ridge=pow(.5+.5*cos(curl),.67);
        const depth=(.0031+.0028*sat(.21,.46,v))*fluting*(2*ridge-1);
        const freedom=long?sat(.25,.87,v):sat(.72,.97,v);
        const freeSide=.12+.88*sat(0,.55,s);
        const windage=(.32+.68*edge)*lerp(freeSide,1,freedom);
        const billow=waving*windage*((long?.038:.040)*asym+.024*seam+.006*narrow);
        const round=depth+billow+hem+.00085*(1-edge);
        const tilt=top*(.012*x-.116*pow(Math.max(0,z),1.49)*(1-.30*abs(x))+.005*sin(3*theta));
        const drop=down*(.026*sin(theta*3.6+.3)+.013*seam+.007*narrow+.013*abs(half)-.016*hand*smoothstep(abs(half),.12,.95));
        const drift=down*(long?.049:.016)+.009*waving*windage*sin(v*6+theta);
        const px=x*(rx+round)+drift+.010*top+.00045*hand*(1-edge);
        const pz=zb+rz*(1+z)+z*round+.04*billow-.036*down*asym;
        const py=y+tilt+drop-.011*down*asym+.007*sin(theta*3.1)*waving;
        const valley=1-.22*max0(-asym)*waving-.23*max0(-seam)*waving;
        shading.push(ridge,fluting,(.90+.1*edge)*valley*(long?.97:1));
        return [px,py,pz];
      }
      const max0=x=>Math.max(0,x);
      if(!long){
        // Reuse the Blender collar's rolled lip, double wall and UV stations.
        // Interpolate both normals and positions so the original macro view
        // stays intact at the end of a portrait-to-figure camera move.
        const geo=neck.geometry,attrs=geo.attributes;
        const points=attrs.position.clone(),far=geo.clone();
        for(let i=0;i<points.count;i++){
          const u=clamp(1-attrs.uv.getX(i)/19.5,0,1);
          const q=clamp(attrs.uv.getY(i)/4.2,0,1);
          const v=q<.38?q*1.36:.5168+(q-.38)*.4832/.62;
          const inner=q>0&&q<.281&&abs((q-.006)/(.274/11)-Math.round((q-.006)/(.274/11)))<.0001;
          const wall=inner?-.0044:0;
          const p=vertex(u,v,wall);
          if(q===0){
            const dx=-sin(TAU*u), dz=cos(TAU*u), sw=pow(abs(dx),.82);
            const h=.098+.014*dx+.011*sw-.107*pow(Math.max(0,dz),1.36)*(1-pow(abs(dx),.76)*.46);
            const base=lerp(-.007,.112,Math.max(0,(h+.004)/.116));
            const bead=clamp(attrs.position.getY(i)-base,0,.0025);
            p[1]+=bead;
            const radius=clamp((attrs.position.getX(i)-.016)*dx+attrs.position.getZ(i)*dz-(.175*dx*dx+.147*dz*dz),-.005,.002);
            p[0]+=dx*radius;p[2]+=dz*radius;
          }
          points.setXYZ(i,...p);
        }
        far.setAttribute('position',points);far.computeVertexNormals();
        geo.setAttribute('rib',new THREE.Float32BufferAttribute(shading,3));
        geo.morphAttributes.position=[points];geo.morphAttributes.normal=[far.attributes.normal];
        geo.computeBoundingSphere();geo.computeBoundingBox();neck.updateMorphTargets();
        const first=nearMat.onBeforeCompile;
        nearMat.onBeforeCompile=shader=>{
          first(shader);
          shader.fragmentShader=shader.fragmentShader.replace('vec2 threadUV=', 'vec3 baseLight=outgoingLight;vec2 threadUV=');
          coatShader(shader);
        };
        nearMat.customProgramCacheKey=()=> 'graded-collar-v2';
        neck.userData.frameWeight=morph;
        return;
      }
      const cloth=grid('Rear train',m,seg,count,vertex,false);
      cloth.geometry.setAttribute('rib',new THREE.Float32BufferAttribute(shading,3));
      // Keep the whole hem on the animated surface.
      pieces.remove(cloth);
      torso.add(cloth);
    }
    // Blur falls off in shoe space so the contact follows each sole at all angles.
    function floorContact(){
      const plane=new THREE.PlaneGeometry(1.9,1.7);
      const material=new THREE.ShaderMaterial({
        transparent:true,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1,
        uniforms:{night:atmosphere.uTwilight},
        vertexShader:'varying vec2 uvFloor;void main(){uvFloor=position.xy*vec2(1.,-1.);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
        fragmentShader:`varying vec2 uvFloor;uniform float night;
          float spot(vec2 p, vec2 r){vec2 q=p/r;return exp(-dot(q,q));}
          float contact(vec2 p,float s,float z){
            p-=vec2(s*.161,z);
            p=mat2(.981,.194*s,-.194*s,.981)*p;
            float foot=spot(p-vec2(0.,.047),vec2(.064,.143));
            float sole=spot(p-vec2(0.,.098),vec2(.041,.062));
            float heel=spot(p+vec2(0.,.018),vec2(.038,.046));
            float reflection=spot(p-vec2(0.,.12),vec2(.04,.18));
            return .45*foot+.55*(sole+heel)+.12*reflection;
          }
          void main(){
            vec2 p=uvFloor;
            float shade=.145*spot(p,vec2(.4,.235))+.069*spot(p-vec2(.125,-.094),vec2(.62,.275));
            shade+=contact(p,1.,.022)+contact(p,-1.,-.053);
            gl_FragColor=vec4(.004,.006,.011,min(.94,shade)*(1.-.25*night));
          }`
      });
      const ink=new THREE.Mesh(plane,material);ink.position.z=.0004;ink.renderOrder=3;ink.name='Footprint occlusion';floor.add(ink);
    }

// The limb sections are specified in millimetres. The ankle and knee shells
// share the same hinge centres as their bearing seats. Keep one batch per
// finish per leg so the panel edges don't each cost a draw call.
function shapeLegs(group,kit) {
  const tau=2*Math.PI, {sin,cos,abs,pow}=Math;
  const sp=(x,n)=>Math.sign(x)*pow(abs(x),n);
  for(const sign of [-1,1]){
    const bins=new Map(), id=sign>0?'R':'L';
    const ankleZ=sign>0?22:-53, kneeZ=sign>0?61:27;
    // All surfaces are described from the outside of the right leg.
    function patch(material,n,rows,point,wrap=false,invert=false){
      if(!bins.has(material))bins.set(material,{p:[],i:[],uv:[]});
      const {p,i,uv}=bins.get(material);
      const offset=p.length/3, pitch=wrap?n:n+1;
      for(let j=0;j<rows.length;j++)for(let k=0;k<pitch;k++){
        const [x,y,z]=point(k/n,rows[j],j);
        p.push(.001*x*sign,.001*y,.001*z);
        uv.push(k/n,j/(rows.length-1));
      }
      for(let j=0;j<rows.length-1;j++)for(let k=0;k<n;k++){
        const a=offset+j*pitch+k,b=a-k+(k+1)%pitch;
        if((sign<0)!==invert)i.push(a,a+pitch,b,b,a+pitch,b+pitch);
        else i.push(a,b,a+pitch,b,b+pitch,a+pitch);
      }
    }
    function closeEnd(key,n,point,reverse=false){
      const {p,i,uv}=bins.get(key), start=p.length/3,mean=[0,0,0];
      for(let k=0;k<n;k++){
        const q=point(k/n);
        p.push(sign*q[0]*.001,q[1]*.001,q[2]*.001);
        uv.push(.5+.5*sin(tau*k/n),.5+.5*cos(tau*k/n));
        q.forEach((v,a)=>mean[a]+=v/n);
      }
      p.push(sign*mean[0]*.001,mean[1]*.001,mean[2]*.001);
      uv.push(.5,.5);
      for(let k=0;k<n;k++){
        const a=start+k,b=start+(k+1)%n;
        if((sign<0)!==reverse)i.push(start+n,b,a);
        else i.push(start+n,a,b);
      }
    }
    const lerp=(a,b,t)=>a+(b-a)*t;
    function sample(rows,f){
      const q=Math.min(rows.length-1.000001,Math.max(0,f)*(rows.length-1));
      const i=Math.floor(q);
      return rows[i].map((v,k)=>lerp(v,rows[i+1][k],q-i));
    }
    // A surface-following narrow bead, with a parallel-transported local basis.
    function bead(key,path,r=1.15){
      const pts=path.map(v=>new THREE.Vector3(...v));
      let a=new THREE.Vector3(1,0,0);
      const stations=pts.map((p,j)=>{
        const t=pts[Math.min(pts.length-1,j+1)].clone().sub(pts[Math.max(0,j-1)]).normalize();
        if(abs(a.dot(t))>.96)a.set(0,0,1);
        const b=t.clone().cross(a).normalize();
        a=b.clone().cross(t).normalize();
        return [p,a,b];
      });
      patch(key,6,stations,(u,[p,a,b])=>p.clone().addScaledVector(a,r*cos(tau*u)).addScaledVector(b,r*sin(tau*u)).toArray(),true);
    }
    // Body rings: height, x centre, z centre, width radius, front and back
    // radii. Sharpen only the anterior ridge, keeping the calf belly rounded.
    function limb(f,row,lift=0){
      const [y,x,z,w,front,back,keel=0]=row;
      const s=sin(f), c=cos(f);
      return [x+(w+lift)*sp(s,.92), y, z+sp(c,.94)*((c<0?back:front)+lift)+keel*pow(Math.max(c,0),10)];
    }
    function cladding(rows,arcs){
      patch('gap',36,rows,(u,row)=>limb(u*tau,row,-2.4),true);
      for(const [start,end,key,lift] of arcs){
        const cuts=Math.ceil(7*(end-start));
        const section=[0,.012,...Array.from({length:cuts-1},(_,i)=>(i+1)/cuts),.988,1];
        patch(key,section.length-1,rows,(u,row,j)=>{
          const t=section[Math.round(u*(section.length-1))], trim=(j===0||j===rows.length-1)?-1.35:0;
          return limb(lerp(start,end,t),row,lift+trim-((t===0||t===1)?1.7:0));
        });
      }
    }
    const thigh=[
      [-1118,143,kneeZ,44,42,43],[-1103,142,kneeZ,51,49,49],[-1092,141,kneeZ-1,55,52,53],
      [-1067,139,kneeZ-3,59,57,57],[-1023,133,kneeZ-6,68,65,64],
      [-969,126,kneeZ-11,76,73,70],[-906,118,kneeZ-18,83,79,80],
      [-840,110,kneeZ-24,87,86,88],[-778,104,kneeZ-28,87,88,90],
      [-715,99,kneeZ-31,83,84,86],[-651,96,kneeZ-33,76,77,76],[-595,95,kneeZ-34,67,69,69]
    ];
    cladding(thigh,[[-.70,.54,'shell',1.8],[.571,1.075,'dark',1.3],[1.106,2.565,'shell',0],
      [2.60,4.66,'dark',.2],[4.70,5.55,'joint',.1]]);
    for(const f of [-.722,.557,1.09,2.59]){
      bead('gap',thigh.map(row=>limb(f,row,.1)),1.42);
      bead('joint',thigh.map(row=>limb(f-.042,row,1.05)),.97);
    }
    for(const h of [.305,.445,.579]){
      const p=Array.from({length:19},(_,i)=>{
        const t=i/18;
        return limb(1.105+t*1.48,sample(thigh,h+.101*pow(1-t,1.7)),.03);
      });
      bead('gap',p,1.62);bead('joint',p.map(([x,y,z])=>[x,y-2.4,z]),.71);
    }
    // The calf is deepest on its rear half, then narrows above the ankle.
    const calf=[
      [-1559,161,ankleZ,31,31,30],[-1543,161,ankleZ+1,39,38,34],
      [-1538,161,ankleZ+2,40,41,36],[-1510,160,lerp(ankleZ,kneeZ,.10),41,44,38,2],
      [-1454,158,lerp(ankleZ,kneeZ,.23),45,49,43,3],[-1389,155,lerp(ankleZ,kneeZ,.38),50,55,53,4],
      [-1325,153,lerp(ankleZ,kneeZ,.53),57,61,65,4],[-1260,151,lerp(ankleZ,kneeZ,.68),63,64,72,4],
      [-1211,148,lerp(ankleZ,kneeZ,.82),62,64,71,3],[-1169,146,kneeZ-2,57,61,63,2],
      [-1145,144,kneeZ,51,56,52],[-1133,143,kneeZ,48,51,44],[-1118,143,kneeZ,39,39,39]
    ];
    cladding(calf,[[-.91,.478,'shell',1.3],[.517,1.048,'joint',.45],[1.087,2.676,'shell',.68],
      [2.71,4.06,'dark',0],[4.097,5.338,'shell',.45]]);
    for(const f of [-.928,.50,1.066,2.696,-2.207]){
      bead('gap',calf.map(row=>limb(f,row,.1)),1.28);
      bead('joint',calf.map(row=>limb(f-.04,row,1.16)),.91);
    }
    // Inset swept tibial plate and the canted lower lip under the patella.
    const inset=calf.slice(2,10).map((row,j)=>[row,[.04,.29,.52,.68,.72,.81,.89,.93][j]]);
    const shin=(u,[row,width])=>{
      const p=limb(width*(2*u-1)-.16,row,3.23);
      if(row[0]>-1212)p[1]-=29*(1-abs(2*u-1));
      return p;
    };
    patch('dark',17,inset,shin);
    for(const u of [0,1])bead('joint',inset.map(q=>shin(u,q)),1.08);
    // Bearing race. Axis points along X and each stepped profile is revolved
    // in the YZ plane, including an inset black gasket and a machined centre.
    function race(cx,cy,cz,size){
      const revolved=(key,profile,n=28)=>{
        patch(key,n,profile,(u,[x,r])=>[cx+size*x,cy-size*r*sin(u*tau),cz+size*r*cos(u*tau)],true);
      };
      revolved('gap',[[-59,4],[-59,24],[-54,31],[-41,35],[41,35],[54,31],[59,24],[59,4]]);
      revolved('joint',[[-50,29],[-50,34.3],[-46,36],[46,36],[50,34.3],[50,29]]);
      for(const s of [-1,1]){
        const turn=path=>s>0?path:path.map(([x,r])=>[-x,r]).reverse();
        revolved('shell',turn([[49,31],[53,33],[58,33],[61,30],[61,24],[58,22]]));
        revolved('edge',turn([[59.5,31.9],[61.5,30],[61.5,28.2],[60,27.1]]));
        revolved('dark',turn([[59,21.8],[61,20.1],[61,17],[60,15],[60,5],[60,0.6]]));
        revolved('joint',turn([[59,12.4],[60.7,11.6],[60.7,10.5],[59,10.1]]),20);
      }
    }
    race(143,-1118,kneeZ,1);
    race(161,-1556,ankleZ,.679);
    // Split distal thigh cuff. The lower cut-out follows the locking pin,
    // while the paired runners stop behind the movable knee guard.
    const cut=(u,t)=>{
      const f=(u-.5)*2.47, s=abs(sin(f)), q=.014+.096*(1-s)+t*.067;
      return limb(f,sample(thigh,q),t>.24?2.8:1.8);
    };
    patch('joint',24,[0,.23,.4,1],cut);
    bead('gap',Array.from({length:25},(_,i)=>cut(i/24,1)),1.72);
    bead('edge',Array.from({length:25},(_,i)=>cut(i/24,.27)),.89);
    for(const side of [-1,1]){
      const f=.775*side;
      bead('dark',[limb(f,thigh[3],-11),limb(f,thigh[2],1),limb(f,thigh[1],.8),[143+side*34,-1116,kneeZ+31],[143+side*27,-1127,kneeZ+26]],6.1);
      const [cx,cy,cz]=limb(f,sample(thigh,.154),2);
      const pin=(u,[r,h])=>[cx+r*cos(u*tau)*cos(f)+h*sin(f),cy+r*sin(u*tau),cz-r*cos(u*tau)*sin(f)+h*cos(f)];
      patch('edge',14,[[5.8,-1],[5.8,1.5],[4.5,2.6],[2,2.6]],pin,true);
      patch('gap',8,[[2,2.2],[.15,2.2]],pin,true);
    }
    // Short shell enclosing the joint and a tapered raised kneecap.
    const cap=[
      [-1243,4,71,68],[-1236,16,75,67],[-1214,33,83,66],[-1193,43,88,62],
      [-1161,44,87,58],[-1135,37,81,52],[-1115,27,67,43],[-1108,16,57,42]
    ];
    function knee(u,[y,w,midZ,edgeZ]){
      const t=u*2-1,f=abs(t);
      return [149+w*t,y-5*f, kneeZ+lerp(midZ,edgeZ,.29*f+.71*pow(f,2.35))-1.3*t];
    }
    patch('shell',20,cap,knee);
    for(const u of [0,1])bead('joint',cap.map(row=>knee(u,row)),1.35);
    const edge=[...cap.map(row=>knee(0,row)).reverse(),...cap.map(row=>knee(1,row))];
    patch('dark',1,edge,(u,[x,y,z])=>[lerp(x,145,u*.15),y+u*3,z-u*31],false,true);
    const lip=Array.from({length:25},(_,i)=>{
      const t=i/12-1,w=abs(t);
      return [149+t*48,-1254+40*w,kneeZ+68-28*t*t];
    });
    bead('gap',lip,3);bead('edge',lip.map(([x,y,z])=>[x,y-2,z]),1.35);
    // Foot coordinates follow a relaxed 11-degree toe-out. Height is
    // measured from the floor, keeping the heel and toe on exactly -1.655.
    const yaw=.195, foot=(x,h,z)=>[161+cos(yaw)*x+sin(yaw)*z,h-1655,ankleZ+cos(yaw)*z-sin(yaw)*x];
    // The sole is swept along its length. The instep is cut away from
    // underneath instead of lowering the shoe or floating the heel.
    const plan=[
      [-53,12,0,21],[-52,25,0,22],[-47,34,0,23],[-33,39,0,24],[-13,40,0,25],
      [-3,39,0,25],[.5,39,2,25],[3,39,12,25],[16,38,12,25],[36,39,8,24],
      [49,41,3,23],[60,43,0,22],[83,47,0,21],[112,49,0,20],[128,48,0,20],
      [141,44,.6,20],[150,35,2.4,20],[154,21,3.6,19],[155,8,5,17]
    ];
    function sole(u,[z,w,b,t]){
      const c=cos(tau*u),frac=.5+.5*sp(c,.27);
      return foot(-sp(sin(tau*u),.32)*(w-1.3*abs(c)),lerp(b,t,frac),z);
    }
    patch('rubber',28,plan,sole,true);
    for(const s of [-1,1]){
      bead('leather',plan.map(([z,w,b,t])=>foot(s*(w-.65),t-3,z)),1.6);
      bead('gap',plan.map(([z,w,b,t])=>foot(s*(w-.9),t-6,z)),1.03);
    }
    const upper=[
      [-52,12,20,47],[-50,23,17,59],[-45,31,17,72],[-37,35,17,80],
      [-24,37,19,91],[-8,38,19,98],[6,38,19,101],[20,37,18,100],
      [32,37,18,93],[47,38,17,80],[62,41,17,67],[78,44,16,56],
      [94,46,16,52],[113,47,16,48],[130,46,16,45],[142,39,15,42],
      [150,29,14,37],[153,15,14,32],[154,4,14,28]
    ];
    function boot(u,[z,w,base,top],extra=0){
      const t=u*tau, c=cos(t);
      return foot(-(w+extra)*sp(sin(t),.74),base+(top-base)*(.40+.5*extra/200+(c>0?.6:.4)*sp(c,.72))+extra*c,z);
    }
    patch('leather',32,upper,(u,row)=>boot(u,row),true);
    closeEnd('leather',32,u=>boot(u,upper[0]),true);
    closeEnd('leather',32,u=>boot(u,upper[upper.length-1]));
    closeEnd('rubber',28,u=>sole(u,plan[0]),true);
    closeEnd('rubber',28,u=>sole(u,plan[plan.length-1]));
    const vamp=upper.slice(11);
    patch('dark',22,vamp,(u,row,k)=>boot((u-.5)*.573,row,k>=vamp.length-2?.59:1.32));
    bead('joint',Array.from({length:19},(_,i)=>boot((i/18-.5)*.58,vamp[0],2)),1.15);
    for(const s of [-1,1]){
      bead('joint',upper.slice(5,15).map(row=>boot(s*.156,row,.56)),1.06);
      bead('gap',upper.slice(3,16).map(row=>boot(s*.172,row,.96)),1.33);
      bead('joint',upper.slice(3,9).map((row,i)=>boot(s*(.112+i*.044),row,.62)),1.18);
    }
    const cuff=[[86,34,31],[91,38,33],[94,39,35],[99,39,36],[105,38,35],[108,37,34]];
    patch('dark',32,cuff,(u,[y,x,z])=>foot(x*sin(u*tau),y,z*cos(u*tau)),true);
    for(const [key,{p,i,uv}] of bins){
      const g=new THREE.BufferGeometry();
      g.setAttribute('position',new THREE.Float32BufferAttribute(p,3));
      g.setAttribute('uv',new THREE.Float32BufferAttribute(uv,2));
      g.setIndex(i);g.computeVertexNormals();
      kit.add('Leg_'+id+'_'+key,g,key);
    }
  }
}

      function shapeArms(group, kit) {
        // Dimensions below are millimetres in the torso's rest pose. The same
        // tool paths are reflected at the centreline, including triangle winding.
        const {add} = kit;
        const V = (x,y,z) => new THREE.Vector3(x,y,z);
        const polar = (origin, d, n) => origin.clone().addScaledVector(d,n);
        const tau = Math.PI * 2;
        for (const sign of [-1,1]) {
          const side = sign > 0 ? 'L' : 'R';
          const emit = (name, finish, vertices, faces) => {
            const g = new THREE.BufferGeometry();
            g.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
            g.setIndex(faces);
            g.computeVertexNormals();
            add('Arm_'+side+'_'+name,g,finish);
          };
          const frame = (a,b,reference=V(1,0,0)) => {
            const axis = b.clone().sub(a).normalize();
            const z = axis.clone().cross(reference).normalize();
            const x = z.clone().cross(axis);
            const at = (t,u=0,v=0) => a.clone().lerp(b,t).addScaledVector(x,u).addScaledVector(z,v);
            return {at,x,z,axis};
          };
          // Turn an elliptic section about an arbitrary bone. Partial turns
          // leave open channels for the gaskets between overlapping plates.
          function turn(name,finish,F,rows,n=20,arc=null,form=null) {
            const pts=[], idx=[], stride=n+(arc?1:0);
            for (let j=0;j<rows.length;j++) {
              const [t,rx,rz=rx,dx=0,dz=0] = rows[j];
              for (let i=0;i<stride;i++) {
                const u=i/n;
                const a=arc ? arc[0]+(arc[1]-arc[0])*u : tau*u;
                const c=Math.cos(a), s=Math.sin(a);
                const [v,k] = form ? form(t,a,u,rows[j],j) : [t,1];
                const p=F.at(v,dx+rx*c*k,dz+rz*s*k);
                pts.push(sign*p.x*.001,p.y*.001,p.z*.001);
                if(j && i<n) {
                  const q=(j-1)*stride+i, r=(j-1)*stride+(i+1)%stride;
                  if(sign>0) idx.push(q,r,q+stride,r,r+stride,q+stride);
                  else idx.push(q,q+stride,r,r,q+stride,r+stride);
                }
              }
            }
            emit(name,finish,pts,idx);
          }
          function pin(name,finish,p,axis,r,length,n=12) {
            const mid=frame(polar(p,axis,-length*.5),polar(p,axis,length*.5),
              Math.abs(axis.z)<.86?V(0,0,1):V(1,0,0));
            turn(name,finish,mid,[[0,.01],[0,.84*r],[.11,r],[.89,r],[1,.84*r],[1,.01]],n);
          }
          function joint(name,p,axis,r,half) {
            pin(name+'_drum','joint',p,axis,r,2*half,24);
            for(const end of [-1,1]) {
              const out=axis.clone().multiplyScalar(end);
              const q=polar(p,out,half);
              pin(name+'_race','edge',q,out,.88*r,3,24);
              pin(name+'_bushing','gap',polar(q,out,1.7),out,.73*r,1.5,24);
              pin(name+'_cap','joint',polar(q,out,2.4),out,.6*r,2.4,20);
              pin(name+'_socket','dark',polar(q,out,3.6),out,.22*r,1,6);
            }
          }
          const shoulder=V(226,-142,-18), elbow=V(294,-435,-4), wrist=V(268,-681,82);
          const upper=frame(shoulder,elbow), fore=frame(elbow,wrist);
          turn('Deltoid','joint',upper,[
            [-.185,.1],[-.17,26],[-.13,46],[-.07,57],[0,61],[.1,56],[.18,33],[.2,.1]
          ],24);
          turn('Humerus','dark',upper,[
            [.05,45,47],[.08,53,55],[.17,57,61],[.33,58,64],[.51,53,57],
            [.68,45,50],[.84,40,41],[.86,40,40],[.867,39,39],[.872,36,36],[.873,.1]
          ],28);
          turn('Biceps','shell',upper,[
            [.18,54,56],[.21,58,63],[.34,59,66],[.5,55,61],[.68,47,53],[.81,42,47],
            [.845,40,44],[.85,38,41]
          ],20,[.54,2.64],(t,a,u)=>[t+.022*Math.cos(a),1-.06*Math.pow(2*u-1,10)]);
          turn('ElbowSeat','gap',upper,[[.84,34],[.89,36],[.91,36],[.985,28],[1.05,24]],20);
          turn('BicepHem','edge',upper,[[.846,39.7,40.6],[.851,40.7,41.5],[.859,40.4,41],[.864,39,40]],28);
          joint('Elbow',elbow,upper.x,27,49);
          turn('ElbowBall','dark',fore,[[-.099,1,1,0,15],[-.09,13,15,0,15],[-.06,20,23,0,15],[0,24,27,0,15],[.07,22,25,0,15],[.119,12,14,0,15],[.131,.1,.1,0,15]],20);
          for (const k of [-1,1]) {
            const F=frame(fore.at(-.01,39*k),fore.at(.25,44*k));
            turn('Fork','joint',F,[[-.29,.01],[-.23,5,14],[-.13,7,20],[0,8,22],
              [.31,8,23],[.68,8,22],[.84,7,19],[1,3,13]],14);
          }

          // Two rounded guard leaves rise on either side of the elbow. Their
          // radii taper independently in depth and width towards the wrist.
          const guard=[
            [.024,39,32],[.049,46,37],[.08,51,44],[.13,55,50],[.21,57,57],
            [.32,57,59],[.44,54,56],[.57,49,51],[.72,43,45],[.79,40,42],[.83,39,40]
          ];
          const guardForm=(t,a,u)=>{
            const notch=.067*Math.sin(a)**2*Math.max(0,1-t/.28);
            const edge=.041*Math.pow(Math.abs(2*u-1),18);
            return [t+notch+.014*Math.cos(a)*(t-.32),1-edge];
          };
          turn('VambraceLiner','gap',fore,guard.map(([t,w,d])=>[t,w-2,d-2]),40,null,
            (t,a)=>[guardForm(t,a,.5)[0]-.006,1]);
          turn('VambraceRim','joint',fore,[[.013,35,26],[.021,40,31],[.027,42,34],[.035,42,34]],40,null,
            (t,a)=>[guardForm(t,a,.5)[0],1]);
          turn('Vambrace','shell',fore,guard,24,[.48,2.55],guardForm);
          turn('VambraceReturn','dark',fore,guard,32,[2.57,tau+.46],guardForm);
          for (const a of [.505,2.525]) {
            turn('VambraceBinding','edge',fore,guard.slice(1,-1),3,[a-.016,a+.016],
              (t,f,u)=>[guardForm(t,f,.5)[0],1.002-.009*(2*u-1)**2]);
          }
          turn('GauntletSeal','rubber',fore,[[.76,40],[.79,41],[.84,39],[.94,36],[.97,23],[.97,.1]],24);
          turn('Cuff','dark',fore,[[.765,41,43],[.772,45,47],[.78,46,48],[.8,46,48],[.81,44,46],
            [.822,43,45],[.91,41,43],[.925,40,42],[.93,37,39],[.931,31,33]],32);
          turn('CuffBevel','joint',fore,[[.91,40,42],[.913,42,44],[.922,42,44],[.928,39,41]],30);
          turn('CuffLip','edge',fore,[[.771,44,46],[.775,46.4,48.4],[.78,46.4,48.4],[.783,45,47]],30);
          for (const a of [.74,2.28]) {
            const d=fore.x.clone().multiplyScalar(Math.cos(a)).addScaledVector(fore.z,Math.sin(a));
            for(const [t,r] of [[.173,54.5],[.866,43.5]]) {
              const center=polar(fore.at(t),d,r);
              pin('FlushScrew','joint',center,d,3.25,2.9);
              pin('ScrewSocket','gap',polar(center,d,1.55),d,1.5,.6,6);
            }
          }

          // The thumb sits forward of the palm. The transverse knuckle row
          // rolls around the ulna, presenting the narrow profile from the side.
          const back=V(.817,0,.576), palm=frame(wrist,V(249,-779,143),back);
          joint('Wrist',wrist,palm.z,18.5,28);
          turn('Carpal','joint',palm,[[.03,13,19],[.08,18,24],[.19,19,25],[.27,20,28]],18);
          turn('Palm','rubber',palm,[[.18,17,23],[.30,21,29],[.48,21,35],[.7,19,40],
            [.9,15,42],[.976,10,40],[1,.1,.1]],24);
          const shellRows=[[.21,17,24],[.25,21,27],[.39,24,33],[.6,25,40],[.83,22,44],[.92,19,44],[.945,14,42]];
          for(const [a,b] of [[-1.56,-.72],[-.695,.57],[.595,1.54]]) {
            turn('Metacarpal','shell',palm,shellRows,10,[a,b],(t,f,u)=>[
              t+.057*Math.sin(f)-.026*Math.sin(f)**2,1-.11*(2*u-1)**8
            ]);
          }
          for (const k of [-1,1]) pin('PalmRivet','edge',palm.at(.77,18,k*26),palm.x,2.2,2.6);

          function digit(name,points,width,axis) {
            for(let i=0;i<3;i++){
              const A=points[i], B=points[i+1], last=i===2;
              const r=width*(1-.103*i), F=frame(A,B,axis);
              // Recessed hinge between two chamfered, hollow-backed phalanges.
              pin(name+'_Hinge','gap',A,F.z,r*.93,r*1.91,10);
              for(const end of [-1,1]) pin(name+'_Pin','joint',polar(A,F.z,r*.95*end),F.z,r*.53,r*.22,8);
              const plate = last ? [[.09,.73],[.19,.96],[.5,.92],[.78,.81],[.935,.62],[1,.32],[1,.01]]
                                 : [[.09,.68],[.17,1],[.3,1],[.73,.88],[.82,.83],[.9,.7]];
              turn(name+'_Phalanx','dark',F,plate.map(([t,w])=>[t,w*r,w*r*.94]),10);
              turn(name+'_Shield','joint',F,[[.2,r,r*.93],[.26,r*1.12,r],[.63,r*1.01,r*.92],[.73,r*.85,r*.82]],
                6,[-1.19,1.19],(t,f,u)=>[t-.047*Math.cos(f),1-.07*(2*u-1)**6]);
            }
          }
          const fingers=[
            ['Index', 30,9.5,1.01, 1.00],
            ['Middle',10,9.9,1.02, 1.08],
            ['Ring', -10,9.3,.99, 1.02],
            ['Little',-30,8.3,.92, .84]
          ];
          for (const [name,offset,w,t,len] of fingers){
            const A=palm.at(t,0,offset);
            const B=A.clone().addScaledVector(V(-6,-39,12),len);
            const C=B.clone().addScaledVector(V(-11,-25,1),len);
            const D=C.clone().addScaledVector(V(-16,-15,-7),len);
            digit(name,[A,B,C,D],w,back);
          }
          digit('Thumb',[palm.at(.34,-6,27),V(224,-746,149),V(209,-767,157),V(205,-787,151)],10.6,V(.33,-.1,.94));
        }
      }


function shapeChest(group,kit) {
  const {grid,loft,rod,box,pipe}=kit;
  // Design coordinates in millimetres. d is distance down from the collar.
  const {sqrt,exp,sin,cos,PI,abs,max,min}=Math, tau=2*PI;
  const g=(x)=>exp(-x*x), smooth=(t)=>t*t*(3-2*t), lerp=(a,b,t)=>a+(b-a)*t;
  const point=([x,d,z])=>[x*.001,-d*.001,z*.001];
  const panel=(name,key,m,n,f,flip=true)=>grid(name,key,m,n,(u,v)=>point(f(u,v)),flip);
  function trim(name,key,curve,r=1.4,count=42) {
    panel(name,key,count,6,(u,v)=>{
      const [x,d,z]=curve(u),[x0,d0,z0]=curve(max(0,u-.001)), [x1,d1,z1]=curve(min(1,u+.001));
      const dx=x1-x0,dd=d1-d0,dz=z1-z0,h=Math.hypot(dx,dz)||1,l=Math.hypot(h,dd);
      const a=tau*v,b=r*cos(a),c=r*sin(a);
      return [x+(-dz*b-dx*dd*c/l)/h,d+h*c/l,z+(dx*b-dz*dd*c/l)/h];
    });
  }
  const pad=(name,key,x,d,z,w,h,b)=>box(name,key,point([x,d,z]),[w*.001,h*.001,b*.001]);
  function rivet(x,d,z,r=3,key='joint'){
    rod('Flush stud',key,point([x,d,z-1.3]),point([x,d,z+.7]),.001*r,.00083*r,12);
  }
  loft('Arming doublet','rubber',[
    [-.694,0,-.008,.086,.056],[-.650,0,-.005,.144,.079],[-.592,0,0,.152,.091],
    [-.531,0,0,.139,.089],[-.490,0,0,.128,.087],[-.420,0,0,.130,.091],
    [-.344,0,0,.146,.097],[-.295,0,-.005,.155,.108],[-.220,0,-.008,.183,.118],
    [-.140,0,-.008,.191,.117],[-.065,0,-.010,.189,.112],[-.013,0,-.010,.139,.092],
    [.006,0,-.010,.079,.070]
  ],42);
  // Pectoral shell. The central gutter is recessed between two rolled seams.
  function pec(u,v) {
    const a=(u-.5)*3.46,s=sin(a),c=cos(a),k=s*s;
    const x=s*(182+18*sin(v*PI*.86)+5*v),w=abs(x);
    const base=219+25*sin(PI*k)-7*k;
    const d=lerp(20+46*k,base,v);
    const roll=sin(v*PI),split=g(w/9.4);
    const z=c*(119+26*roll+11*v)+max(0,c)*(
      40*g((w-109)/81)*g((v-.59)/.36)-9*g((w-28)/42)*g((v-.54)/.5)-
      10*split+3.8*g((w-14.7)/5)-8*g((1-v)/.085));
    return [x,d,z];
  }
  panel('Cuirass • vaulted chest','dark',88,28,pec);
  panel('Sternum • inlay','gap',4,22,(u,v)=>{
    const [x,d,z]=pec(.5+.013*(u-.5),v);return [x,d,z+.55];
  });
  for(const s of [-1,1]){
    trim('Sternum • rolled seam','edge',t=>pec(.5+s*.022,t),1.55,27);
  }
  for(const t of [.2,.31,.56,.88]){
    const [x,d,z]=pec(.5,t);rivet(x,d,z+1.4,4.3);
  }
  // Sweep the floating rib flange around the torso, with a high central arch.
  function flange(u,v) {
    const [x0,d0,z0]=pec(u,1),a=(u-.5)*3.46,s=sin(a),c=cos(a),k=s*s;
    const q=sin(v*PI),x=x0*(1-.092*v+.045*q);
    const d=lerp(d0-3,249+79*smooth(min(1,k*1.41))-17*max(0,k-.69),v);
    const z=lerp(143*c+8*c*g((abs(x)-100)/64),147*c,v)-6*c*q-2*g(x/5);
    return [x,d,z];
  }
  panel('Cuirass • floating rib flange','shell',68,13,flange);
  trim('Cuirass • top welt','edge',t=>flange(t,0),1.85,68);
  trim('Cuirass • under welt','edge',t=>flange(t,1),1.7,68);
  panel('Cuirass • folded return','joint',68,3,(u,v)=>{
    const [x,d,z]=flange(u,0),p=pec(u,.985);
    return [lerp(x,p[0],v),lerp(d,p[1],v)-1.6*sin(PI*v),lerp(z,p[2],v)];
  });
  panel('Cuirass • inner rim','dark',68,2,(u,v)=>{
    const [x,d,z]=flange(u,1);
    return [x*(1-.09*v),d+v,z*(1-.2*v)];
  });
  panel('Cuirass • medial seam','edge',6,14,(u,v)=>{
    const [x,d,z]=flange(.5,v);return [x+4*(u-.5),d,z+1.4*sin(u*PI)];
  });
  // Recessed side plates run behind the central overlapping lames.
  function rib(u,v){
    const a=(u-.5)*3.8,s=sin(a),c=cos(a),k=s*s;
    const d=lerp(257+39*k,509,v),x=s*(167-40*v+4*cos(v*PI));
    const z=c*(119-17*v+2*cos(PI*v*5))+3*g((abs(s)-.74)/.036);
    return [x,d,z];
  }
  panel('Oblique • flex jacket','leather',56,20,rib);
  for(const s of [-1,1]){
    for(let i=0;i<2;i++){
      const start=.5+s*(.221+i*.062);
      trim('Oblique • piping',i?'dark':'joint',t=>rib(start+s*.023*(1-t),t),i?2.6:1.35,23);
    }
  }
  function ab(j,u,v){
    const a=(u-.5)*2.48,s=sin(a),c=cos(a),k=s*s,
          r=[163,148,137,121],h=[259,356,430,507],lift=[-56,75,74,56];
    const blend=sin(v*PI),x=s*(lerp(r[j],r[j+1],v)+4*blend);
    const d=lerp(h[j]-10-lift[j]*k,h[j+1]-lift[j+1]*k,v);
    const z=c*(lerp(128-10*j,122-10*j,v)+11*blend+10*g((abs(x)-62)/37)*blend
      -5.2*g(x/5.8)+1.65*g((abs(x)-6.7)/2.9)+2*g(v/.14));
    return [x,d,z];
  }
  for(let j=0;j<3;j++){
    panel('Plackart • articulated lame','dark',64,16,(u,v)=>ab(j,u,v));
    for(const s of [-1,1]){
      trim('Plackart • fluting','shell',t=>ab(j,.5+s*.015,t),1.3,16);
    }
    trim('Plackart • return','gap',t=>ab(j,t,1),1.55,49);
  }
  // Wrapped sash and turned belt edges. A second, loose keeper folds over the strap.
  function belt(u,v) {
    const a=(u-.5)*tau,s=sin(a),c=cos(a),q=sin(PI*v);
    return [(141+6*v+q*1.2)*s,488+46*v+13*c-2.8*s,(106+5*v+q*1.8)*c];
  }
  panel('Waist • leather belt','leather',76,6,belt);
  for(const v of [0,1]) trim('Belt • turned edge','shell',u=>belt(u,v),2.25,76);
  for(const v of [.09,.91]) trim('Belt • running stitch','joint',u=>belt(u,v),.54,76);
  for(let i=-28;i<=28;i++){
    if(i>=-12 && i<=7)continue;
    panel('Belt • twill','rubber',1,3,(u,v)=>{
      const [x,d,z]=belt(.5+(i*7+v*15+u*1.15)/880,.15+.7*v);
      return [x,d,z+.62];
    });
  }
  const claspD=522;
  const loop=[[37,-18],[48,-18],[51,-15],[52,13],[49,17],[33,18],[30,14],[29,-13],[31,-17]]
      .map(([x,d])=>point([x,claspD+d,112.8-(x-32)*.21]));
  pipe('Belt • iron buckle','steel',loop,.0039,true);
  pad('Belt • pin post','joint',37,claspD,113,10,23,6);
  panel('Belt • tongue','dark',24,7,(u,v)=>{
    const x=-71+u*102+5*(2*v-1)**2*g(u/.14);
    return [x,claspD+(v-.5)*27-.025*x,116.5-.0028*x*x+sin(PI*v)];
  });
  for(const v of [0,1]) trim('Belt • lining','joint',u=>{
    const x=-71+u*102+5*g(u/.14);
    return [x,claspD+(v-.5)*27-.025*x,116.5-.0028*x*x];
  },1.13,16);
  for(const x of [-52,-32,-12,8,22]){
    const z=117.4-.0028*x*x;
    rivet(x,claspD-.025*x,z,2.7,'joint');rivet(x,claspD-.025*x,z+.71,1.6,'gap');
  }
  rod('Belt • prong','edge',point([21,claspD,118]),point([50,claspD,111]),.0017);
  // Shingled central fauld. Upper plates stand proud of those beneath.
  const tips=[539,609,653,698,742,828], widths=[63,68,70,68,65,61];
  function chevron(j,u,v) {
    const t=2*u-1,f=(sqrt(t*t+.007)-.08366)/.92;
    const x=t*lerp(widths[j],widths[j+1],v);
    const d=lerp(tips[j]-7-(j?39:0)*f,tips[j+1]-(j===4?44:39)*f,v);
    const z=lerp(105+j*7.4,124+j*5.3,v)-(16+v*3)*f-2*t*t+1.6*sin(v*PI);
    return [x,d,z];
  }
  for(let j=0;j<5;j++) {
    panel('Fauld • chevron','shell',28,9,(u,v)=>chevron(j,u,v));
    panel('Fauld • underside','gap',28,2,(u,v)=>{
      const [x,d,z]=chevron(j,u,1);return [x,d+1.4*v,z-v*14];
    });
    trim('Fauld • burnished lip','edge',u=>chevron(j,u,1),1.33,32);
    trim('Fauld • shadow', 'gap', u=>{const [x,d,z]=chevron(j,u,1);return [x,d+2.4,z-.4]},1.81,32);
    for(const h of [0,1]){
      panel('Fauld • side return','dark',2,8,(u,v)=>{
        const [x,d,z]=chevron(j,h,v);return [x,d,z-u*21];
      },h===0);
      trim('Fauld • edging','shell',t=>chevron(j,h,t),1.2,11);
    }
  }
  // The two tassets ride over each hip, flaring clear of the femur.
  function hip(s,j,u,v) {
    const a=lerp(.315+.055*j,PI-.32,u),c=cos(a),k=sin(a),f=1-max(0,c*c);
    const r=lerp(j?180:142,j?197:189,v)+(j?3.2:6.3)*sin(PI*v);
    const d=lerp(j?626+28*f:527+6*c,(j?743:653)+33*f,v);
    const tuck=j?0:g(v/.27);
    const x=s*(r-4*tuck)*k**(.752+tuck*.138);
    const depth=lerp(j?103:101,j?114:115,v)+(j?3:6)*sin(PI*v);
    const shift=(s>0?31:-1)*smooth(min(1,max(0,(d-547)/132)));
    const z=shift+(depth-5*tuck)*Math.sign(c)*abs(c)**(.76+.19*tuck)+3.8*g((a-.58)/.125)-1.2*g((a-.83)/.08);
    return [x,d,z];
  }
  for (const s of [-1,1])for(let j=0;j<2;j++) {
    const side=(u,v)=>hip(s,j,u,v);
    panel('Tasset • flared wing','shell',34,12,side,s>0);
    panel('Tasset • return','gap',34,2,(u,v)=>{
      const [x,d,z]=side(u,1);return [x*(1-.036*v),d+1.25*v,z*(1-.09*v)];
    },s>0);
    panel('Tasset • sidewall','dark',2,10,(u,v)=>{
      const [x,d,z]=side(0,v);return [x-s*1.5*u,d,z-u*12];
    },s<0);
    trim('Tasset • hem','joint',t=>side(t,1),1.72,40);
    trim('Tasset • bound edge','edge',t=>side(0,t),1.65,14);
  }
}


    shapeChest(pieces,kit);
    shapeArms(pieces,kit);
    shapeLegs(pieces,kit);
    drape(false);
    drape(true);
    weldByFinish(pieces);
    floorContact();
  };
})();
