import * as THREE from 'three';
import { seededRandom } from './geometry';

const noise = `
  float hash(vec2 p) { return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
  float noise2(vec2 p) {
    vec2 cell=floor(p), f=fract(p);
    f=f*f*(3.0-2.0*f);
    return mix(mix(hash(cell),hash(cell+vec2(1,0)),f.x),
      mix(hash(cell+vec2(0,1)),hash(cell+vec2(1)),f.x),f.y);
  }`;

export function makeSky(time) {
  const material = new THREE.ShaderMaterial({
    side:THREE.BackSide, depthWrite:false, uniforms:{uTime:time},
    vertexShader:`varying vec3 vRay;
      void main(){ vRay=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
    fragmentShader:`varying vec3 vRay; uniform float uTime;
      ${noise}
      void main(){
        vec3 ray=normalize(vRay);
        vec2 p=ray.xy/max(.28,-ray.z);
        float fade=smoothstep(-.09,.54,ray.y);
        vec3 sky=mix(vec3(.42,.46,.59),vec3(.034,.065,.139),fade);
        float band=exp(-abs(ray.y-.09)*6.0);
        float haze=noise2(p*vec2(3.,18.)+vec2(uTime*.009,0.));
        sky+=band*(.5+.5*haze)*vec3(.135,.055,.085);
        vec2 tile=p*65.0;
        vec2 star=fract(tile)-vec2(.19+.62*hash(floor(tile)+.5),.19+.62*hash(floor(tile)+4.2));
        float seed=hash(floor(tile));
        float dotLight=exp(-dot(star,star)*480.0);
        float rays=exp(-abs(star.x)*95.-abs(star.y)*13.)+exp(-abs(star.y)*95.-abs(star.x)*13.);
        sky+=step(.936,seed)*smoothstep(.02,.18,ray.y)*(.76+.17*sin(seed*300.+uTime*.72))*
          (dotLight*.77+step(.985,seed)*rays*.32)*vec3(.91,.87,.74);
        vec2 moon=p-vec2(.34,.165);
        float r=length(moon);
        sky+=vec3(.25,.17,.09)*exp(-r*18.)+vec3(.15,.105,.06)*exp(-r*45.);
        float disc=1.-smoothstep(.0325,.034,r);
        float crater=noise2(moon*120.)*.07+noise2(moon*310.)*.025;
        sky=mix(sky,vec3(1.,.92,.75)-crater,disc);
        sky+=(hash(floor(gl_FragCoord.xy))-.5)*.012;
        gl_FragColor=vec4(sky,1.);
      }`,
  });
  const sky=new THREE.Mesh(new THREE.SphereGeometry(125,36,24),material);
  sky.renderOrder=-10;
  return sky;
}

export function makeSnow(time, count) {
  const random=seededRandom(791), quad=new THREE.PlaneGeometry(1,1);
  const geometry=new THREE.InstancedBufferGeometry().copy(quad);
  quad.dispose();
  const seeds=[];
  for(let i=0;i<count;i++) seeds.push(random(),random(),random(),random());
  geometry.setAttribute('aFlake',new THREE.InstancedBufferAttribute(new Float32Array(seeds),4));
  geometry.instanceCount=count;
  const material=new THREE.ShaderMaterial({
    transparent:true, depthWrite:false, uniforms:{uTime:time},
    vertexShader:`attribute vec4 aFlake; uniform float uTime; varying vec2 vUv; varying float vAlpha;
      void main(){
        float t=uTime*(.32+.43*aFlake.w);
        vec3 center=vec3((aFlake.x-.5)*53.,mod(aFlake.y*24.-t,24.)-1.,aFlake.z*43.-30.);
        center.x+=sin(t*.61+aFlake.y*34.)*.56;
        center.z+=cos(t*.40+aFlake.x*29.)*.36;
        vec4 view=modelViewMatrix*vec4(center,1.);
        float size=mix(.024,.075,aFlake.w*aFlake.w);
        view.xy+=position.xy*size; vUv=uv;
        vAlpha=(.28+.53*aFlake.w)*smoothstep(1.,5.,-view.z)*smoothstep(-.75,.8,center.y);
        gl_Position=projectionMatrix*view;
      }`,
    fragmentShader:`varying vec2 vUv; varying float vAlpha;
      void main(){float r=length(vUv-.5)*2.; float a=(1.-smoothstep(.14,1.,r))*vAlpha;
        gl_FragColor=vec4(.9,.94,1.,a);}`,
  });
  const mesh=new THREE.Mesh(geometry,material);
  mesh.frustumCulled=false;
  mesh.renderOrder=4;
  return mesh;
}

// String bulbs, sleigh dust, and the one-shot donation burst share the same soft light brush.
function sparkles(positions, sizes, seeds, uniforms, motion, color) {
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
  geometry.setAttribute('aSize',new THREE.Float32BufferAttribute(sizes,1));
  geometry.setAttribute('aSeed',new THREE.Float32BufferAttribute(seeds,3));
  const material=new THREE.ShaderMaterial({
    transparent:true, blending:THREE.AdditiveBlending, depthWrite:false, uniforms,
    vertexShader:`uniform float uTime,uPixels,uBurst; uniform vec3 uSleigh,uSource;
      attribute float aSize; attribute vec3 aSeed;
      varying float vPower;
      void main(){
        vec3 p=position; float size=aSize;
        float pulse=exp(-max(0.,uBurst)*1.6);
        vPower=.83+.13*sin(uTime*(1.+aSeed.y)+aSeed.x*35.);
        ${motion}
        vec4 view=modelViewMatrix*vec4(p,1.);
        gl_Position=projectionMatrix*view;
        gl_PointSize=clamp(size*uPixels/max(.1,-view.z),1.,115.);
      }`,
    fragmentShader:`varying float vPower;
      void main(){
        vec2 p=gl_PointCoord*2.-1.; float r=dot(p,p);
        float halo=exp(-r*5.)*.22, core=exp(-r*44.);
        vec3 col=mix(${color},vec3(1.,.95,.79),core);
        gl_FragColor=vec4(col,(core+halo)*(1.-smoothstep(.70,1.,r))*vPower);
      }`,
  });
  const points=new THREE.Points(geometry,material);
  points.frustumCulled=false; points.renderOrder=3;
  return points;
}

export function makeLights(lamps,uniforms) {
  const random=seededRandom(91), positions=[],sizes=[],seeds=[];
  for(const [x,y,z,size] of lamps) {
    positions.push(x,y,z); sizes.push(size); seeds.push(random(),random(),random());
  }
  return sparkles(positions,sizes,seeds,uniforms,'vPower*=1.+1.25*pulse; size*=1.+.42*pulse;','vec3(1.,.48,.12)');
}

export function makeGoldenParticles(uniforms, burst) {
  const random=seededRandom(burst?217:724), positions=[],sizes=[],seeds=[];
  for(let i=0;i<(burst?95:68);i++) {
    positions.push(0,0,0); sizes.push((burst?.09:.045)+random()*(burst?.17:.13)); seeds.push(random(),random(),random());
  }
  const motion=burst ? `
    float age=clamp(uBurst-aSeed.y*.20,0.,2.4), angle=aSeed.x*6.28318;
    p=uSource+vec3(cos(angle)*(1.+aSeed.z*2.9)*age,
      (2.1+aSeed.y*3.9)*age-2.*age*age, sin(angle)*(1.+aSeed.z*2.)*age);
    vPower*=step(.001,age)*(1.-smoothstep(.85,2.05,age))*step(uBurst,2.35);
  ` : `
    float tail=fract(aSeed.x+uTime*.34);
    p=uSleigh+vec3(-.7-tail*5.0, .12+sin(tail*6.+aSeed.z*12.)*(.04+tail*.24)-tail*.35,
      (aSeed.y-.5)*(.05+tail*.62));
    vPower*=1.-smoothstep(.35,1.,tail);
  `;
  return sparkles(positions,sizes,seeds,uniforms,motion,'vec3(1.,.64,.21)');
}

export function makeSmoke(time, chimney) {
  const material=new THREE.ShaderMaterial({
    transparent:true, depthWrite:false, side:THREE.DoubleSide, uniforms:{uTime:time},
    vertexShader:`varying vec2 vUv; void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`varying vec2 vUv; uniform float uTime; ${noise}
      void main(){
        float y=vUv.y, drift=sin(y*5.-uTime*.41)*y*.10+y*.18;
        float plume=1.-smoothstep(.02,.075+.22*y,abs(vUv.x-.40-drift));
        float mist=noise2(vec2(vUv.x*6.,y*6.-uTime*.29));
        gl_FragColor=vec4(.74,.77,.85,plume*mist*(1.-y)*smoothstep(0.,.12,y)*.38);
      }`,
  });
  const smoke=new THREE.Mesh(new THREE.PlaneGeometry(2.5,3.1),material);
  smoke.position.copy(chimney); smoke.position.y+=1.47;
  return smoke;
}
