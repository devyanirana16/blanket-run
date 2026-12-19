import * as THREE from 'three';
import { Facets, Model } from './geometry';
import { lodgeSite, snowHeight } from './landscape';

function lightString(model, lamps, points, spacing) {
  const path = new THREE.CatmullRomCurve3(points.map(p => new THREE.Vector3(...p)));
  const length = path.getLength(), count = Math.ceil(length / spacing);
  let previous = path.getPointAt(0).toArray();
  for (let i=0;i<=count;i++) {
    const p = path.getPointAt(i / count).toArray();
    if (i) model.beam(previous,p,.021,'#38352d',5);
    lamps.push([p[0],p[1]-.047,p[2],.40]);
    model.oval([p[0],p[1]-.056,p[2]],[.045,.069,.045],i%5===0?'#eb9869':'#ffcc7c');
    previous = p;
  }
}

export function makeLodge() {
  const group=new THREE.Group(), frame=new Model(), glass=new Model(), lamps=[];
  const logs=['#93563f','#a96143','#93523d','#a26347'];
  const beam='#633f35', edge='#b47e56', frost='#d5deea';
  frame.box([0,.22,0],[5.8,.42,4.35],'#657287');
  frame.box([0,1.73,0],[5.45,2.85,4.05],'#814a35');
  for (let i=0;i<11;i++) {
    const y=.44+i*.255;
    for (const side of [-1,1]) {
      frame.box([0,y,side*2.05],[5.60,.223,.15],logs[i%4]);
      frame.box([side*2.74,y,0],[.16,.223,4.27],logs[(i+1)%4]);
    }
  }
  const gables=new Facets();
  for (const side of [-1,1]) gables.face([-2.78,3.12,side*2.07],[0,5.19,side*2.07],[2.78,3.12,side*2.07],'#92533b');
  frame.parts.push(gables.geometry());
  for(let i=0;i<7;i++) frame.box([0,3.2+i*.25,2.09],[5.18-i*.66,.024,.04],beam);
  const pitch=.643, roofHalf=3.25, roofLength=roofHalf/Math.cos(pitch);
  for(const side of [-1,1]){
    const rotation=[0,0,-side*pitch], x=side*roofHalf/2, y=5.2-roofHalf/2*Math.tan(pitch);
    frame.box([x,y,0],[roofLength,.24,4.95],beam,rotation);
    frame.box([x,y+.16,0],[roofLength+.13,.22,5.04],frost,rotation);
    frame.beam([0,5.18,2.48],[side*3.29,2.72,2.48],.10,edge);
    for(let i=0;i<8;i++){
      const z=-2.28+i*.65;
      frame.oval([side*3.25,2.87,z],[.15,.09,.43],'#c7d5e2');
    }
  }
  frame.beam([0,5.39,-2.52],[0,5.39,2.52],.145,'#e2e5ee');
  frame.box([1.38,4.80,-.8],[.56,1.75,.58],'#855f59');
  for(let i=0;i<4;i++) frame.box([1.38,4.48+i*.27,-.80],[.575,.035,.60],'#b18c7a');
  frame.box([1.38,5.72,-.8],[.75,.18,.73],'#5b5354');
  frame.box([1.38,5.83,-.8],[.79,.10,.76],frost);

  // Window panes and mullions face out from each wall.
  function windowAt(x,y,z,w,h,angle=0) {
    const normal=[Math.sin(angle),0,Math.cos(angle)], tangent=[Math.cos(angle),0,-Math.sin(angle)];
    function place(dx,dy,depth) {return [x+tangent[0]*dx+normal[0]*depth,y+dy,z+tangent[2]*dx+normal[2]*depth];}
    frame.box(place(0,0,0),[w+.20,h+.20,.16],beam,[0,angle,0]);
    glass.box(place(0,0,.1),[w,h,.05],'#ffcf83',[0,angle,0]);
    frame.box(place(0,0,.15),[.065,h+.04,.05],beam,[0,angle,0]);
    frame.box(place(0,0,.15),[w+.03,.07,.05],beam,[0,angle,0]);
    frame.box(place(0,-h*.5-.07,.1),[w+.3,.10,.3],edge,[0,angle,0]);
    frame.box(place(0,-h*.5-.008,.12),[w+.32,.045,.32],frost,[0,angle,0]);
    lamps.push([...place(0,0,.18),w*1.28]);
  }
  windowAt(-1.73,1.65,2.15,1.04,1.17);
  windowAt(1.73,1.65,2.15,1.04,1.17);
  for (const z of [-1.07,.92]) windowAt(2.85,1.65,z,.85,1.08,Math.PI/2);
  windowAt(-2.85,1.65,0,1.05,1.08,-Math.PI/2);
  frame.box([0,1.42,2.17],[1.12,2.19,.19],beam);
  frame.box([0,1.38,2.29],[.91,2.04,.10],'#266055');
  frame.add(new THREE.TorusGeometry(.23,.067,6,20),'#315642',[0,1.66,2.37]);
  frame.oval([0,1.9,2.4],[.09,.062,.045],'#cd4944');
  glass.oval([.34,1.26,2.37],[.047,.047,.035],'#ffce79');
  frame.add(new THREE.CylinderGeometry(.46,.46,.12,20),beam,[0,3.94,2.15],[1,1,1],[Math.PI/2,0,0]);
  glass.add(new THREE.CylinderGeometry(.354,.354,.13,20),'#ffcb78',[0,3.94,2.20],[1,1,1],[Math.PI/2,0,0]);
  frame.box([0,3.94,2.29],[.048,.73,.05],beam);
  frame.box([0,3.94,2.29],[.73,.048,.05],beam);
  lamps.push([0,3.94,2.34,.95]);

  frame.box([0,.31,2.70],[5.80,.27,1.38],edge);
  frame.box([0,.23,3.52],[1.45,.22,.47],edge);
  frame.box([0,.11,3.86],[1.68,.15,.48],'#9b775e');
  for (const side of [-1,1]) {
    for(const x of [.86,2.62]) frame.box([side*x,.85,3.20],[.13,.94,.14],beam);
    frame.box([side*1.76,1.26,3.2],[1.96,.12,.17],edge);
    frame.box([side*1.76,1.34,3.2],[2.01,.055,.19],frost);
    for(let i=0;i<6;i++) frame.box([side*(1.00+.27*i),.84,3.2],[.065,.7,.07],edge);
    frame.box([side*2.64,1.58,3.12],[.16,2.48,.17],beam);
  }
  frame.box([0,2.81,2.66],[5.93,.15,1.43],beam,[.15,0,0]);
  frame.box([0,2.91,2.66],[6.00,.088,1.48],frost,[.15,0,0]);
  lightString(frame,lamps,[[-3.22,2.71,2.55],[-1.65,3.81,2.55],[0,5.10,2.55],[1.63,3.82,2.55],[3.22,2.71,2.55]],.33);
  lightString(frame,lamps,[[-2.82,2.72,3.39],[-1.45,2.53,3.40],[0,2.67,3.40],[1.42,2.52,3.40],[2.82,2.72,3.39]],.30);
  lightString(frame,lamps,[[3.25,2.73,2.35],[3.25,2.48,.0],[3.25,2.73,-2.35]],.39);
  for (const [x,y,z,w,h,d,color] of [[-2.0,.68,2.67,.62,.44,.42,'#a94843'],[-1.50,.60,2.83,.42,.31,.37,'#536e67']]) {
    frame.box([x,y,z],[w,h,d],color);
    frame.box([x,y,z],[.095,h+.012,d+.016],'#dfae62');
  }
  const panes=new THREE.Mesh(glass.geometry(), new THREE.MeshBasicMaterial({vertexColors:true}));
  group.add(frame.mesh(),panes);
  group.position.set(lodgeSite.x,snowHeight(lodgeSite.x,lodgeSite.z),lodgeSite.z);
  group.rotation.y=lodgeSite.yaw;
  group.updateMatrixWorld();
  const toWorld=point=>group.localToWorld(new THREE.Vector3(...point));
  return {group, panes, lamps:lamps.map(([x,y,z,size])=>[...toWorld([x,y,z]).toArray(),size]),
    chimney:toWorld([1.38,5.86,-.8]), door:toWorld([0,1.1,3])};
}

export function makeSleigh() {
  const model=new Model(), gold='#e8b967', red='#b93942';
  const profile=new THREE.Shape();
  profile.moveTo(-1.12,.76); profile.quadraticCurveTo(-.99,.12,-.61,.16);
  profile.lineTo(.55,.16); profile.quadraticCurveTo(.98,.18,1.08,.80);
  profile.quadraticCurveTo(.77,.53,.46,.52); profile.lineTo(-.39,.51);
  profile.quadraticCurveTo(-.75,.90,-1.12,.76);
  model.add(new THREE.ExtrudeGeometry(profile,{depth:.68,bevelEnabled:true,bevelThickness:.045,bevelSize:.04,bevelSegments:2,steps:1}),red,[0,0,-.34]);
  for(const z of [-.43,.43]){
    for(const x of [-.62,.56]) model.beam([x,-.13,z],[x,.30,z],.052,gold);
    const runner=new THREE.CatmullRomCurve3([[-1.23,-.03],[-.98,-.17],[.70,-.17],[1.13,-.10],[1.31,.12],[1.22,.22]].map(([x,y])=>new THREE.Vector3(x,y,z)));
    model.add(new THREE.TubeGeometry(runner,18,.048,6,false),gold);
  }
  model.oval([-.70,.68,0],[.43,.47,.35],'#925438');
  model.oval([.14,.71,0],[.28,.35,.25],red);
  model.oval([.18,1.08,0],[.21,.20,.19],'#f2c5a2');
  model.oval([.31,1.03,.05],[.15,.18,.14],'#eee5da');
  model.add(new THREE.ConeGeometry(.23,.43,10),red,[.12,1.32,0],[1,1,1],[0,0,.44]);
  model.oval([.03,1.52,0],[.085,.085,.085],'#fff1d4');
  for(const [x,z] of [[2.38,.20],[3.93,-.06]]){
    model.oval([x,.47,z],[.49,.23,.18],'#99694c');
    model.beam([x+.23,.52,z],[x+.41,.87,z],.11,'#99694c');
    model.oval([x+.49,.89,z],[.25,.14,.13],'#ad7c59');
    for(const side of [-1,1]){
      const dz=z+side*.11;
      model.beam([x-.24,.41,dz],[x-.51,.08,dz],.05,'#785442');
      model.beam([x+.20,.41,dz],[x+.48,.20,dz],.05,'#785442');
      model.beam([x+.37,.98,dz],[x+.22,1.28,dz+side*.09],.034,gold);
      model.beam([x+.28,1.15,dz],[x+.40,1.27,dz],.025,gold);
    }
    model.oval([x+.73,.88,z],[.055,.052,.055],'#df6a54');
  }
  model.beam([.69,.69,.18],[4.05,.55,.17],.014,gold);
  const sleigh=model.mesh();
  sleigh.scale.setScalar(.66);
  return sleigh;
}
