import * as THREE from 'three';
import { Facets, Model, seededRandom } from './geometry';

export const lodgeSite = { x: 5.2, z: -2.7, yaw: -.68 };

export function snowHeight(x, z) {
  return .22 * Math.sin(x * .23 + z * .15) + .15 * Math.cos(z * .36 - x * .11)
    + .9 * Math.exp(-((x + 9) ** 2 + (z - 2) ** 2) / 35);
}

function mountains(random) {
  const faces = new Facets();
  function peak(x, z, width, height, distant) {
    const sides = 11;
    const crest = [x + width * (random() - .5) * .4, height - 1, z - 2];
    const ridges = Array.from({length:sides}, (_, n) => {
      const angle = (n + (random() - .5) * .25) * Math.PI * 2 / sides;
      const radius = width * (.8 + random() * .4);
      const vx = Math.cos(angle) * radius, vz = Math.sin(angle) * radius * .64;
      const snowline = .42 + random() * .33;
      return [
        [x + vx, -2.5, z + vz],
        [x + vx * .64, height * (.18 + random() * .13), z + vz * .65],
        [crest[0] + vx * (1 - snowline), height * snowline - 1, crest[2] + vz * (1 - snowline)],
        [crest[0] + vx * .15, height * (.79 + random() * .11) - 1, crest[2] + vz * .17],
      ];
    });
    const rock = distant ? ['#536385','#667198','#6a7699'] : ['#384764','#485777','#596782'];
    const ice = distant ? ['#a1adca','#c3c9db','#a8b4ce'] : ['#ccdaea','#a3b4d0','#dfdeec'];
    for (let n = 0; n < sides; n++) {
      const a = ridges[n], b = ridges[(n + 1) % sides];
      for (let k = 0; k < 3; k++) {
        faces.face(a[k], a[k+1], b[k], (k === 2 ? ice : rock)[n % 3]);
        const seam = k === 1 && n % 3 === 0;
        faces.face(b[k], a[k+1], b[k+1], (k === 2 || seam ? ice : rock)[(n + 1) % 3]);
      }
      faces.face(a[3], crest, b[3], ice[n % 3]);
    }
  }
  for (let x = -85; x < 100; x += 13) peak(x, -61 - random() * 5, 17 + random() * 9, 14 + random() * 12, true);
  for (const [x, h, w] of [[-61,15,22],[-40,15,21],[-21,20,20],[-7,12,18],[8,17,18],[23,13,20],[38,18,24],[58,15,23]]) {
    peak(x, -39 - random() * 4, w, h, false);
  }
  return new THREE.Mesh(faces.geometry(), new THREE.MeshLambertMaterial({vertexColors:true, side:THREE.DoubleSide}));
}

function pineGeometry() {
  const model = new Model(), branches = new Facets();
  model.add(new THREE.CylinderGeometry(.11, .22, 2.4, 7), '#584943', [0, 1.2, 0]);
  const green = ['#1c4149','#2d5155','#26454d'];
  const snow = ['#94adc4','#bbcedc','#9db8c8'];
  for (let tier = 0; tier < 5; tier++) {
    const y = .55 + tier * .8, radius = 1.48 - tier * .245, h = 1.82 - tier * .14;
    const rim = [], shoulder = [], snowEdge = [];
    for (let i = 0; i < 16; i++) {
      const angle = i * Math.PI / 8 + tier * .35;
      const tip = i % 2 === 0, r = radius * (tip ? 1 : .61);
      const x = r * Math.cos(angle), z = r * Math.sin(angle);
      rim.push([x, y + (tip ? -.11 : .22), z]);
      snowEdge.push([x * .97, y + (tip ? .045 : .37), z * .97]);
      shoulder.push([x * .46, y + h * .55, z * .46]);
    }
    const apex = [0, y + h, 0];
    for (let i = 0; i < 16; i++) {
      const j = (i + 1) % 16;
      branches.face(rim[i], snowEdge[i], rim[j], green[i % 3]);
      branches.face(rim[j], snowEdge[i], snowEdge[j], green[i % 3]);
      branches.face(snowEdge[i], shoulder[i], snowEdge[j], snow[i % 3]);
      branches.face(snowEdge[j], shoulder[i], shoulder[j], snow[i % 3]);
      branches.face(shoulder[i], apex, shoulder[j], snow[(i+1) % 3]);
      branches.face(rim[j], [0, y + .18, 0], rim[i], green[i % 3]);
    }
  }
  model.parts.push(branches.geometry());
  return model.geometry();
}

function forest(random, narrow) {
  const trees = [];
  for (let i = 0; i < (narrow ? 95 : 160); i++) {
    const x = (random() - .5) * 82, z = -33 + random() * 35;
    if (z > -9 && x > -1 && x < 13) continue;
    trees.push([x, z, .45 + random() * .94]);
  }
  trees.push([-10, 4, 1.32], [-7, -3.2, .82], [-4, -4.8, .72], [11.9, 2, 1.48], [14.2, 6, 1.65], [1, -9, .9]);
  const mesh = new THREE.InstancedMesh(pineGeometry(), new THREE.MeshLambertMaterial({vertexColors:true, side:THREE.DoubleSide}), trees.length);
  const transform = new THREE.Object3D();
  trees.forEach(([x,z,scale], i) => {
    transform.position.set(x, snowHeight(x,z), z);
    transform.rotation.y = random() * Math.PI;
    transform.scale.setScalar(scale);
    transform.updateMatrix();
    mesh.setMatrixAt(i, transform.matrix);
  });
  return mesh;
}

function ground() {
  const geometry = new THREE.PlaneGeometry(160, 94, 84, 54).rotateX(-Math.PI / 2).translate(0, 0, -16);
  const position = geometry.attributes.position, colors = [];
  const shadow = new THREE.Color('#647fa6'), snow = new THREE.Color('#b6c9db'), light = new THREE.Color('#f0b58a');
  for (let i=0; i<position.count; i++) {
    const x=position.getX(i), z=position.getZ(i);
    position.setY(i, snowHeight(x,z));
    const color = shadow.clone().lerp(snow, .54 + .22 * Math.sin(x * .36 + z * .21));
    color.lerp(light, .76 * Math.exp(-((x-4.5)**2 + (z-.5)**2) / 9));
    colors.push(color.r, color.g, color.b);
  }
  geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  geometry.computeVertexNormals();
  return new THREE.Mesh(geometry, new THREE.MeshLambertMaterial({vertexColors:true}));
}

function pathAndFence(lights) {
  const model = new Model(), trail = new Facets();
  const path = new THREE.CatmullRomCurve3([[4.1,-.9],[3.1,1.4],[2,4.3],[4,7.6],[3,10.4],[-2,14],[-7,20]].map(([x,z])=>new THREE.Vector3(x,0,z)));
  let previous;
  for (let i = 0; i <= 56; i++) {
    const t = i / 56, p = path.getPoint(t), d = path.getTangent(t);
    const width = .64 + t * .95;
    const sides = [-1,1].map(k => {
      const x=p.x+d.z*width*k, z=p.z-d.x*width*k;
      return [x,snowHeight(x,z)+.045,z];
    });
    if (previous) {
      trail.face(previous[0], sides[0], previous[1], '#8596ad');
      trail.face(previous[1], sides[0], sides[1], '#8596ad');
    }
    previous = sides;
  }
  for (const t of [.12,.28,.48,.7]) {
    const p=path.getPoint(t), d=path.getTangent(t), x=p.x+d.z*(1+t), z=p.z-d.x*(1+t), y=snowHeight(x,z);
    model.box([x,y+.37,z],[.11,.76,.11],'#594b46');
    model.box([x,y+.85,z],[.22,.23,.22],'#ffc277');
    model.add(new THREE.ConeGeometry(.22,.16,4),'#3a485a',[x,y+1.04,z],[1,1,1],[0,Math.PI/4,0]);
    lights.push([x,y+.85,z,.64]);
  }
  for (const [x,z,count] of [[-7.5,2.6,6],[7.5,3.5,5]]) {
    let last;
    for (let i=0;i<count;i++) {
      const px=x+i*.8, pz=z-i*.24, y=snowHeight(px,pz);
      model.box([px,y+.43,pz],[.12,.88,.13],'#745945');
      model.box([px,y+.9,pz],[.16,.08,.17],'#d1dae4');
      if (last) for (const level of [.3,.65]) model.beam([last[0],last[1]+level,last[2]],[px,y+level,pz],.043,'#836956',5);
      last=[px,y,pz];
    }
  }
  model.parts.push(trail.geometry());
  return model.mesh();
}

export function addLandscape(scene, lights, narrow) {
  const random = seededRandom(73);
  scene.add(mountains(random), ground(), forest(random,narrow), pathAndFence(lights));
}
