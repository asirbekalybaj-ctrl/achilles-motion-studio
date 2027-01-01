import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';

const $ = id => document.getElementById(id);
const video = $('source');
const msg = text => $('status').textContent = text;
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
let dispose = () => {}, url;
fetch('/example.mp4').then(r => r.blob()).then(blob => {
  $('sample').src = URL.createObjectURL(blob);
});

function reset() {
  dispose();
  dispose = () => {};
  $('exports').hidden = true;
  $('mode').textContent = 'Local preview';
  $('title').textContent = 'Dance comparison';
  $('sample').pause();
  $('sample').hidden = true;
  $('pair').hidden = $('transport').hidden = false;
  $('empty').hidden = false;
  msg('Ready when both files are selected.');
}

$('videoFile').onchange = e => {
  const file = e.target.files[0];
  if (!file) return;
  reset();
  $('videoName').textContent = file.name;
  if (url) URL.revokeObjectURL(url);
  video.src = url = URL.createObjectURL(file);
};
$('rigFile').onchange = e => {
  if (!e.target.files.length) return;
  reset();
  $('rigName').textContent = e.target.files[0].name;
};
$('smooth').oninput = () => $('ms').textContent = $('smooth').value + ' ms';
$('play').onclick = () => video.paused ? video.play() : video.pause();
video.onplay = () => $('play').textContent = 'Pause';
video.onpause = () => $('play').textContent = 'Play';
video.onloadedmetadata = () => $('seek').max = video.duration;
$('seek').oninput = () => video.currentTime = Number($('seek').value);
video.ontimeupdate = () => {
  $('time').textContent = video.currentTime.toFixed(2) + ' s';
  $('seek').value = video.currentTime;
};

async function preview(file) {
  const mount = $('view');
  const model = await new GLTFLoader().loadAsync(file);
  const clip = model.animations[0];
  if (!clip) throw Error('Missing animation');
  const mixer = new THREE.AnimationMixer(model.scene);
  const action = mixer.clipAction(clip).setLoop(THREE.LoopOnce,1);
  action.clampWhenFinished = true;
  action.play();
  const scene = new THREE.Scene();
  scene.add(model.scene);
  const bounds = new THREE.Box3();
  // Include travel, raised hands and leg lifts when framing the camera.
  for (let i=0; i<=12; i++) {
    mixer.setTime(clip.duration*i/12);
    model.scene.updateMatrixWorld(true);
    model.scene.traverse(ob => { if (ob.isSkinnedMesh) ob.computeBoundingBox(); });
    bounds.expandByObject(model.scene);
  }
  const center = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3());
  const h = Math.max(size.y, .01);
  const camera = new THREE.PerspectiveCamera(36,1,h*.005,h*80);
  const renderer = new THREE.WebGLRenderer({antialias:true,alpha:true});
  renderer.setPixelRatio(Math.min(2,window.devicePixelRatio));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  $('empty').hidden = true;
  mount.append(renderer.domElement);
  const controls = new OrbitControls(camera,renderer.domElement);
  controls.target.copy(center);
  const grid = new THREE.GridHelper(h*5,36,0x537078,0x354550);
  grid.position.set(center.x,0,center.z);
  scene.add(grid,new THREE.HemisphereLight(0xfffaf3,0x9eaabe,1.8));
  for (const [x,y,z,power] of [[-2,4,3,2],[2,2,-2,2.4]]) {
    const light = new THREE.DirectionalLight(0xfff4e3,power);
    light.position.set(x,y,z);
    scene.add(light);
  }
  const resize = new ResizeObserver(() => {
    const w=mount.clientWidth, height=mount.clientHeight;
    if (!height || !w) return;
    renderer.setSize(w,height,false);
    camera.aspect = w/height;
    camera.updateProjectionMatrix();
    camera.position.copy(center).add(new THREE.Vector3(0,.1*h,
      1.83*Math.max(h,size.x/camera.aspect)+size.z*.4));
    controls.update();
  });
  resize.observe(mount);
  renderer.setAnimationLoop(() => {
    action.paused = false;
    mixer.setTime(Math.min(clip.duration,video.currentTime));
    renderer.render(scene,camera);
  });
  dispose = () => {
    renderer.setAnimationLoop(null);
    resize.disconnect();
    controls.dispose();
    scene.traverse(o => {
      o.geometry?.dispose();
      for (const m of [o.material].flat().filter(Boolean)) {
        for (const val of Object.values(m)) if (val?.isTexture) val.dispose();
        m.dispose();
      }
    });
    renderer.dispose();
    renderer.domElement.remove();
  };
}

$('inputs').onsubmit = async e => {
  e.preventDefault();
  const v = $('videoFile').files[0], rig = $('rigFile').files[0];
  reset();
  video.pause();
  for (const el of $('inputs').elements) el.disabled = true;
  try {
    if (v.size+rig.size > 2**30) throw Error('Select files under 1 GiB combined.');
    msg('Reading your local files…');
    const res = await fetch('/jobs',{method:'POST',
      headers:{'X-Studio':'local','X-Video-Bytes':String(v.size),'X-Rig':rig.name.split('.').pop().toLowerCase(),
               'X-Smooth':String(Number($('smooth').value)/1000),'X-Fps':$('fps').value},
      body:new Blob([v,rig],{type:'application/octet-stream'})});
    const {token,message} = await res.json();
    if (!res.ok) throw Error(message);
    const base = '/jobs/'+token;
    for (;;) {
      await wait(800);
      const job = await (await fetch(base)).json();
      if (job.state==='failed') throw Error(job.message);
      if (job.state==='done') {
        $('mode').textContent = job.stats.frames+' poses • '+job.stats.fps+' fps';
        break;
      }
      msg(job.message);
    }
    $('glb').href = base+'/dance.glb';
    $('blend').href = base+'/dance.blend';
    $('report').href = base+'/metrics.json';
    $('exports').hidden = false;
    msg('Loading verified animation…');
    try {
      await preview($('glb').href);
      video.currentTime=0;
      msg('Drag to orbit. Scroll to zoom. Both exports verified.');
      await video.play().catch(()=>{});
    } catch (error) {
      console.warn(error);
      msg('Files verified. 3D preview unavailable. Open the Blender file to inspect it.');
    }
  } catch (error) {
    msg(error.message);
  } finally {
    for (const el of $('inputs').elements) el.disabled = false;
  }
};

$('try').onclick = async () => {
  for (const el of $('inputs').elements) el.disabled = true;
  try {
    msg('Building an original dance and a rigged robot locally…');
    const res = await fetch('/samples', {method:'POST',
      headers:{'X-Studio':'local','Content-Type':'application/octet-stream'}});
    if (!res.ok) throw Error((await res.json()).message);
    for (const [id,name] of [['videoFile','step.mp4'],['rigFile','pulse.glb']]) {
      const file = await (await fetch('/'+name)).blob();
      const transfer = new DataTransfer();
      transfer.items.add(new File([file],name,{type:file.type}));
      $(id).files = transfer.files;
      $(id).dispatchEvent(new Event('change'));
    }
    $('fps').value='24';
    msg('Sample loaded. Select Transfer motion to track all 144 poses.');
  } catch (error) {
    msg(error.message);
  } finally {
    for (const el of $('inputs').elements) el.disabled = false;
  }
};
