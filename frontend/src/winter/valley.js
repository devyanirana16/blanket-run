import * as THREE from 'three';
import { addLandscape } from './landscape';
import { makeLodge, makeSleigh } from './lodge';
import { makeGoldenParticles, makeLights, makeSky, makeSmoke, makeSnow } from './atmosphere';

export function createValley(canvas, onFailure) {
  const renderer=new THREE.WebGLRenderer({canvas, antialias:true, alpha:false, powerPreference:'low-power'});
  const scene=new THREE.Scene(), camera=new THREE.PerspectiveCamera(43,1,.15,165);
  let frame=0, disposed=false, paused=false, suspended=false, previous=0, elapsed=0, burstAt=-30;
  let pointerX=0, pointerY=0, scroll=0, narrow=false;
  const target=new THREE.Vector3(), aim=new THREE.Vector3();
  const time={value:0}, sleighPosition={value:new THREE.Vector3()};
  const uniforms={uTime:time,uSleigh:sleighPosition,uPixels:{value:1},uBurst:{value:30},uSource:{value:new THREE.Vector3()}};
  const lamps=[];
  function stop() { cancelAnimationFrame(frame); frame=0; previous=0; }
  function dispose() {
    disposed=true; stop();
    window.removeEventListener('resize',resize);
    window.removeEventListener('pointermove',pointerMove);
    window.removeEventListener('pointerout',pointerOut);
    window.removeEventListener('scroll',onScroll);
    document.removeEventListener('visibilitychange',schedule);
    const geometries=new Set(), materials=new Set();
    scene.traverse(object=>{
      if(object.geometry) geometries.add(object.geometry);
      if(object.material) for(const material of [].concat(object.material)) materials.add(material);
      if(object.isInstancedMesh) object.dispose();
    });
    geometries.forEach(geometry=>geometry.dispose());
    materials.forEach(material=>material.dispose());
    renderer.dispose();
  }
  let lodge, sleigh, sky, smoke, porch;
  try {
    scene.fog=new THREE.FogExp2(0x798ba5,.013);
    scene.add(new THREE.HemisphereLight(0xe0eaff,0x89839a,1.4));
    const moon=new THREE.DirectionalLight(0xffeddc,1.5);
    moon.position.set(-12,18,6); scene.add(moon);
    sky=makeSky(time); scene.add(sky);
    lodge=makeLodge(); scene.add(lodge.group);
    addLandscape(scene,lamps,window.innerWidth<720);
    porch=new THREE.PointLight(0xffac54,22,10,2);
    porch.position.copy(lodge.door); porch.position.z+=.7; scene.add(porch);
    uniforms.uSource.value.copy(lodge.chimney).add(new THREE.Vector3(-.6,-.5,.5));
    sleigh=makeSleigh(); scene.add(sleigh);
    smoke=makeSmoke(time,lodge.chimney); scene.add(smoke);
    scene.add(makeLights([...lamps,...lodge.lamps],uniforms),makeSnow(time,window.innerWidth<720?250:550),
      makeGoldenParticles(uniforms,false),makeGoldenParticles(uniforms,true));
  } catch(error) { dispose(); throw error; }

  function pointerMove(event) {
    if(event.pointerType!=='mouse' || paused) return;
    pointerX=(event.clientX/window.innerWidth-.5)*2;
    pointerY=(event.clientY/window.innerHeight-.5)*2;
  }
  function pointerOut(event) { if(!event.relatedTarget) { pointerX=0; pointerY=0; } }
  function onScroll() { scroll=Math.min(1.5,Math.max(0,window.scrollY/window.innerHeight)); }

  function draw(dt, snap=false) {
    const progress=paused?0:scroll, px=paused?0:pointerX, py=paused?0:pointerY;
    const blend=snap?1:1-Math.exp(-dt*4);
    const aspect=camera.aspect;
    // Keep the lodge below the headline on portrait displays and to its right on desktop.
    const center=narrow?4.4:4.1-Math.min(aspect,2.4)*2.58;
    target.set(center+.16+px*.48+progress*.81,narrow?5.05+py*.16:4.2+py*.22+progress*.4,
      (narrow?20.3:15.8)-progress*2.45);
    camera.position.lerp(target,blend);
    target.set(center+px*.12+progress*1.28, (narrow?5.4:3.15)+progress*.10,-3.6);
    aim.lerp(target,blend); camera.lookAt(aim);
    sky.position.copy(camera.position);
    time.value=elapsed;
    sleigh.position.set(((elapsed*.92+25)%64)-32,8.7+.46*Math.sin(elapsed*.17+.8),-17.4);
    sleigh.rotation.z=.035*Math.sin(elapsed*.28); sleigh.rotation.y=-.18;
    sleighPosition.value.copy(sleigh.position);
    const age=paused?30:elapsed-burstAt, pulse=Math.exp(-age*1.6);
    uniforms.uBurst.value=age;
    porch.intensity=22+pulse*70;
    lodge.panes.material.color.setRGB(1+pulse*.4,1+pulse*.75,1+pulse*.78);
    smoke.quaternion.copy(camera.quaternion);
    renderer.render(scene,camera);
  }
  function tick(now) {
    frame=0;
    if(disposed || suspended || document.hidden || paused) return;
    if(!previous || now-previous >= (narrow?1000/30:1000/40)-1) {
      const dt=previous?Math.min(.1,(now-previous)/1000):1/40;
      previous=now; elapsed+=dt;
      try { draw(dt); } catch(error) { suspended=true; onFailure(error); return; }
    }
    frame=requestAnimationFrame(tick);
  }
  function schedule() {
    stop();
    if(!disposed && !suspended && !document.hidden && !paused) frame=requestAnimationFrame(tick);
  }
  function resize() {
    if(disposed || suspended) return;
    const width=Math.max(1,canvas.clientWidth), height=Math.max(1,canvas.clientHeight);
    narrow=width/height<.95;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,window.innerWidth<720?1.35:2));
    renderer.setSize(width,height,false);
    camera.aspect=width/height; camera.fov=narrow?51:43; camera.updateProjectionMatrix();
    uniforms.uPixels.value=height*renderer.getPixelRatio()/(2*Math.tan(THREE.MathUtils.degToRad(camera.fov/2)));
    onScroll(); draw(0,true);
  }
  try {
    let shaderFailed=false;
    renderer.debug.onShaderError=()=>{shaderFailed=true;};
    resize();
    if(shaderFailed || renderer.getContext().isContextLost()) throw new Error('Winter scene unavailable');
  } catch(error) { dispose(); throw error; }
  window.addEventListener('resize',resize);
  window.addEventListener('pointermove',pointerMove,{passive:true});
  window.addEventListener('pointerout',pointerOut,{passive:true});
  window.addEventListener('scroll',onScroll,{passive:true});
  document.addEventListener('visibilitychange',schedule);
  return {
    dispose,
    suspend(){ suspended=true; stop(); },
    setPaused(value){ paused=value; if(!suspended && !document.hidden) draw(0,true); schedule(); },
    celebrate(){ if(!paused && !suspended) burstAt=elapsed; },
  };
}
