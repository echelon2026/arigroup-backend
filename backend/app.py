from fastapi import FastAPI, UploadFile, File, HTTPException, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
import os
from dotenv import load_dotenv
import qrcode
from io import BytesIO
import uuid
from datetime import datetime
import json

load_dotenv()

app = FastAPI(title="ARIGroup API", version="1.0.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory storage for demo (no Supabase needed)
restaurants_db = {}
models_db = {}
qr_codes_db = {}

# File storage
UPLOAD_DIR = "/tmp/arigroup_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Initialize test data
def init_test_data():
    """Create test restaurants for development"""
    test_restaurants = [
        {
            "id": "pasta-paradise-id",
            "name": "Pasta Paradise",
            "email": "pasta@example.com",
            "phone": "020 1234 5678",
            "address": "123 Main Street",
            "city": "London",
            "created_at": datetime.utcnow().isoformat(),
            "subscription_active": True
        },
        {
            "id": "rosie-1-id",
            "name": "ROSIE MAY LARWOOD",
            "email": "rosie1@example.com",
            "phone": "020 9876 5432",
            "address": "1 Cargreen Road",
            "city": "London",
            "created_at": datetime.utcnow().isoformat(),
            "subscription_active": True
        },
        {
            "id": "rosie-2-id",
            "name": "ROSIE MAY LARWOOD",
            "email": "rosie2@example.com",
            "phone": "020 5555 5555",
            "address": "1 Cargreen Road",
            "city": "London",
            "created_at": datetime.utcnow().isoformat(),
            "subscription_active": True
        }
    ]
    for restaurant in test_restaurants:
        restaurants_db[restaurant["id"]] = restaurant

@app.on_event("startup")
async def startup_event():
    init_test_data()

@app.get("/")
def read_root():
    return {"message": "ARIGroup API", "version": "1.0.0"}

@app.post("/restaurants")
async def create_restaurant(
    name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(None),
    address: str = Form(None),
    city: str = Form(None)
):
    restaurant_id = str(uuid.uuid4())

    restaurant = {
        "id": restaurant_id,
        "name": name,
        "email": email,
        "phone": phone or "",
        "address": address or "",
        "city": city or "",
        "created_at": datetime.utcnow().isoformat(),
        "subscription_active": True
    }

    restaurants_db[restaurant_id] = restaurant
    return restaurant

@app.get("/restaurants/{restaurant_id}")
async def get_restaurant(restaurant_id: str):
    if restaurant_id not in restaurants_db:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurants_db[restaurant_id]

@app.post("/models/upload")
async def upload_model(
    restaurant_id: str = Form(...),
    name: str = Form(...),
    description: str = Form(None),
    scale: float = Form(1.0),
    file: UploadFile = File(...),
    ios_file: UploadFile = File(None)
):
    if not file.filename.lower().endswith(('.obj', '.gltf', '.glb')):
        raise HTTPException(status_code=400, detail="Only OBJ, glTF, and GLB files allowed for the main model")

    if ios_file and ios_file.filename and not ios_file.filename.lower().endswith('.usdz'):
        raise HTTPException(status_code=400, detail="iOS model must be a .usdz file")

    if restaurant_id not in restaurants_db:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    model_id = str(uuid.uuid4())
    file_ext = file.filename.split('.')[-1].lower()

    os.makedirs(f"{UPLOAD_DIR}/{restaurant_id}", exist_ok=True)
    file_path = f"{UPLOAD_DIR}/{restaurant_id}/{model_id}.{file_ext}"

    content = await file.read()
    with open(file_path, 'wb') as f:
        f.write(content)

    usdz_path = None
    if ios_file and ios_file.filename:
        usdz_content = await ios_file.read()
        usdz_path = f"{UPLOAD_DIR}/{restaurant_id}/{model_id}.usdz"
        with open(usdz_path, 'wb') as f:
            f.write(usdz_content)

    model_data = {
        "id": model_id,
        "restaurant_id": restaurant_id,
        "name": name,
        "description": description or "",
        "file_path": file_path,
        "file_type": file_ext,
        "file_size": len(content),
        "scale": scale,
        "usdz_path": usdz_path,
        "has_ios": usdz_path is not None,
        "created_at": datetime.utcnow().isoformat()
    }

    models_db[model_id] = model_data

    return {
        "id": model_id,
        "message": "Model uploaded successfully",
        "file_path": file_path,
        "has_ios": usdz_path is not None
    }

@app.get("/models/{restaurant_id}")
async def list_models(restaurant_id: str):
    models = [m for m in models_db.values() if m["restaurant_id"] == restaurant_id]
    return [
        {
            "id": m["id"],
            "restaurant_id": m["restaurant_id"],
            "name": m["name"],
            "description": m.get("description", ""),
            "file_type": m["file_type"],
            "file_size": m.get("file_size", 0),
            "scale": m.get("scale", 1.0),
            "has_ios": m.get("has_ios", False),
            "created_at": m["created_at"]
        }
        for m in models
    ]

@app.post("/qr/{model_id}")
async def generate_qr(model_id: str):
    if model_id not in models_db:
        raise HTTPException(status_code=404, detail="Model not found")

    model = models_db[model_id]
    restaurant_id = model["restaurant_id"]

    # Create QR code URL pointing to production frontend
    frontend_url = os.getenv("FRONTEND_URL", "https://arigroup.space")
    qr_url = f"{frontend_url}/view/{model_id}"

    # Generate QR code image
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(qr_url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")

    # Save QR image locally
    qr_id = str(uuid.uuid4())
    os.makedirs(f"{UPLOAD_DIR}/qr/{restaurant_id}", exist_ok=True)
    qr_image_path = f"{UPLOAD_DIR}/qr/{restaurant_id}/{qr_id}.png"

    img.save(qr_image_path)

    # Save metadata
    qr_data = {
        "id": qr_id,
        "restaurant_id": restaurant_id,
        "model_id": model_id,
        "code_url": qr_url,
        "qr_image_path": qr_image_path,
        "created_at": datetime.utcnow().isoformat()
    }

    qr_codes_db[qr_id] = qr_data

    return {
        "qr_id": qr_id,
        "qr_url": qr_url,
        "qr_image_url": f"data:image/png;base64,{__import__('base64').b64encode(open(qr_image_path, 'rb').read()).decode()}"
    }

@app.get("/model/{model_id}")
async def get_model_file(model_id: str):
    if model_id not in models_db:
        raise HTTPException(status_code=404, detail="Model not found")

    model = models_db[model_id]
    file_path = model["file_path"]
    file_type = model["file_type"].lower()

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Model file not found")

    media_types = {
        "obj": "text/plain",
        "gltf": "application/json",
        "glb": "model/gltf-binary"
    }
    media_type = media_types.get(file_type, "application/octet-stream")

    from fastapi.responses import FileResponse
    return FileResponse(file_path, media_type=media_type)

@app.get("/model-ios/{model_id}")
async def get_model_ios(model_id: str):
    if model_id not in models_db:
        raise HTTPException(status_code=404, detail="Model not found")

    model = models_db[model_id]
    usdz_path = model.get("usdz_path")

    if not usdz_path or not os.path.exists(usdz_path):
        raise HTTPException(status_code=404, detail="iOS USDZ model not available")

    from fastapi.responses import FileResponse
    return FileResponse(usdz_path, media_type="model/vnd.usdz+zip", filename=f"{model_id}.usdz")

@app.get("/model-info/{model_id}")
async def get_model_info(model_id: str):
    if model_id not in models_db:
        raise HTTPException(status_code=404, detail="Model not found")

    model = models_db[model_id]
    return {
        "id": model["id"],
        "name": model["name"],
        "description": model.get("description", ""),
        "file_type": model["file_type"],
        "scale": model.get("scale", 1.0),
        "has_ios": model.get("has_ios", False),
        "created_at": model["created_at"]
    }

AR_VIEWER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no"/>
<title>ARIGroup AR</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:100%;height:100%;overflow:hidden;background:#000;font-family:system-ui,sans-serif;color:#fff}
#overlay{
  position:fixed;inset:0;z-index:10;
  display:flex;flex-direction:column;align-items:center;justify-content:center;
  background:#000;gap:16px;padding:24px;text-align:center;
}
#overlay.hidden{display:none}
#start-btn{
  background:#e37400;color:#fff;border:none;border-radius:12px;
  padding:14px 40px;font:700 16px sans-serif;cursor:pointer;margin-top:8px;
}
#start-btn:disabled{opacity:.4;cursor:default}
/* CSS reticle — a white ring shown via DOM overlay over the camera feed */
#css-reticle{
  position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);
  width:70px;height:70px;border-radius:50%;
  border:3px solid rgba(255,255,255,0.9);
  pointer-events:none;z-index:5;display:none;
  box-shadow:0 0 0 1px rgba(0,0,0,0.3);
}
#css-reticle.hit{border-color:#fff;box-shadow:0 0 8px rgba(255,255,255,0.6);}
#info{
  position:fixed;bottom:50px;left:50%;transform:translateX(-50%);
  background:rgba(0,0,0,.72);color:#fff;padding:9px 20px;border-radius:20px;
  font:600 13px sans-serif;white-space:nowrap;z-index:10;pointer-events:none;display:none;
}
#exit-btn{
  position:fixed;top:20px;right:20px;z-index:20;
  background:rgba(0,0,0,.65);color:#fff;border:none;border-radius:20px;
  padding:9px 18px;font:700 13px sans-serif;cursor:pointer;display:none;
}
</style>
</head>
<body>
<div id="overlay">
  <h2>AR Viewer</h2>
  <p id="status-p">Checking AR support...</p>
  <button id="start-btn" disabled>Start AR</button>
</div>
<div id="css-reticle"></div>
<div id="info">Move phone slowly over a flat surface...</div>
<button id="exit-btn" onclick="endXR()">Exit</button>

<script src="https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.147.0/examples/js/loaders/GLTFLoader.js"></script>
<script>
var statusP    = document.getElementById('status-p');
var overlay    = document.getElementById('overlay');
var startBtn   = document.getElementById('start-btn');
var infoEl     = document.getElementById('info');
var exitBtn    = document.getElementById('exit-btn');
var cssReticle = document.getElementById('css-reticle');

// --- AR support check ---
if (!navigator.xr) {
  statusP.textContent = 'WebXR not available. Open in Chrome on Android.';
} else {
  navigator.xr.isSessionSupported('immersive-ar').then(function(ok) {
    if (ok) { statusP.textContent = 'Ready — tap Start AR'; startBtn.disabled = false; }
    else    { statusP.textContent = 'AR not supported on this device.'; }
  });
}

// --- XR state ---
var xrSession       = null;
var xrHitTestSource = null;

// --- Three.js — xr.enabled so it owns the XR framebuffer ---
var renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.xr.enabled = true;
document.body.appendChild(renderer.domElement);
renderer.domElement.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;z-index:1;pointer-events:none;';

var scene  = new THREE.Scene();
var camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.01, 20);
camera.matrixAutoUpdate = false;
scene.add(new THREE.HemisphereLight(0xffffff, 0x888888, 2));
var sun = new THREE.DirectionalLight(0xffffff, 1.5);
sun.position.set(1, 3, 2);
scene.add(sun);

// --- 3D Reticle ring (shown in WebGL when surface detected) ---
var reticle3d = new THREE.Mesh(
  new THREE.RingGeometry(0.07, 0.09, 32).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide })
);
reticle3d.matrixAutoUpdate = false;
reticle3d.visible = false;
scene.add(reticle3d);

// --- Model loading ---
var modelTemplate = null;
var placed = [];
statusP.textContent = 'Loading model...';
var MODEL = new URLSearchParams(location.search).get('model')
  || 'https://arigroup-web.vercel.app/models/astronaut.glb';

function makeBox() {
  var g = new THREE.Group();
  var m = new THREE.Mesh(new THREE.BoxGeometry(0.15,0.15,0.15),
    new THREE.MeshStandardMaterial({color:0xe37400}));
  m.position.y = 0.075; g.add(m); return g;
}
new THREE.GLTFLoader().load(MODEL, function(gltf) {
  var obj = gltf.scene;
  var box = new THREE.Box3().setFromObject(obj);
  var sz  = box.getSize(new THREE.Vector3());
  var mx  = Math.max(sz.x, sz.y, sz.z);
  if (mx > 0) {
    var k = 0.3 / mx;
    obj.scale.setScalar(k);
    var c = box.getCenter(new THREE.Vector3());
    obj.position.x -= c.x * k; obj.position.z -= c.z * k;
    obj.position.y -= box.min.y * k;
  }
  modelTemplate = obj;
  statusP.textContent = 'Ready — tap Start AR';
  if (!startBtn.disabled) return;
  navigator.xr && navigator.xr.isSessionSupported('immersive-ar').then(function(ok){
    if (ok) startBtn.disabled = false;
  });
}, undefined, function() {
  modelTemplate = makeBox();
});

// --- Session start ---
startBtn.addEventListener('click', function() {
  overlay.classList.add('hidden');

  // End any lingering session before starting a new one
  var startPromise = xrSession ? xrSession.end().catch(function(){}) : Promise.resolve();

  startPromise.then(function() {
    return navigator.xr.requestSession('immersive-ar', {
      requiredFeatures: ['local', 'hit-test'],
      optionalFeatures: ['dom-overlay'],
      domOverlay: { root: document.body }
    });
  }).then(function(session) {
    xrSession = session;
    session.addEventListener('end', onSessionEnd);

    // Three.js xr.setSession handles updateRenderState + makeXRCompatible
    return renderer.xr.setSession(session).then(function() {
      // AFTER setSession: request hit-test source
      return session.requestReferenceSpace('viewer');
    }).then(function(viewerSpace) {
      return session.requestHitTestSource({ space: viewerSpace });
    }).then(function(hts) {
      xrHitTestSource = hts;
      cssReticle.style.display = 'block';
      infoEl.style.display = 'block';
      exitBtn.style.display = 'block';
      session.addEventListener('select', onSelect);
      // Three.js drives the XR frame loop
      renderer.setAnimationLoop(onXRFrame);
    });

  }).catch(function(e) {
    overlay.classList.remove('hidden');
    statusP.textContent = 'AR failed: ' + (e.message || e);
    startBtn.disabled = false;
  });
});

// End session when tab closes or reloads so it doesn't linger
window.addEventListener('pagehide', function() { if (xrSession) xrSession.end(); });

function endXR() { if (xrSession) xrSession.end(); }

function onSessionEnd() {
  if (xrHitTestSource) { xrHitTestSource.cancel(); xrHitTestSource = null; }
  xrSession = null;
  renderer.setAnimationLoop(null);
  cssReticle.style.display = 'none';
  reticle3d.visible = false;
  infoEl.style.display = 'none';
  exitBtn.style.display = 'none';
  overlay.classList.remove('hidden');
  statusP.textContent = 'Session ended — tap Start AR again';
  startBtn.disabled = false;
}

function onSelect() {
  if (!reticle3d.visible || !modelTemplate) return;
  var clone = modelTemplate.clone();
  clone.matrixAutoUpdate = false;
  clone.matrix.copy(reticle3d.matrix);
  clone.matrixWorldNeedsUpdate = true;
  scene.add(clone);
  placed.push(clone);
  if (placed.length > 30) scene.remove(placed.shift());
  infoEl.textContent = 'Tap again to place another';
}

var _normal = new THREE.Vector3();

function onXRFrame(t, frame) {
  if (!frame) return;

  var refSpace = renderer.xr.getReferenceSpace();
  reticle3d.visible = false;
  cssReticle.classList.remove('hit');

  if (xrHitTestSource && refSpace) {
    var hits = frame.getHitTestResults(xrHitTestSource);
    for (var i = 0; i < hits.length; i++) {
      var hitPose = hits[i].getPose(refSpace);
      if (!hitPose) continue;

      // Surface normal check (Y column of the hit pose matrix)
      var matrix = new THREE.Matrix4().fromArray(hitPose.transform.matrix);
      _normal.setFromMatrixColumn(matrix, 1);

      var surfaceType = null;
      if (_normal.y > 0.85) {
        surfaceType = 'floor';
      } else if (Math.abs(_normal.y) < 0.15) {
        surfaceType = 'wall';
      }

      if (surfaceType) {
        reticle3d.matrix.copy(matrix);
        reticle3d.matrixWorldNeedsUpdate = true;
        reticle3d.visible = true;
        cssReticle.classList.add('hit');
        if (placed.length === 0) infoEl.textContent = surfaceType === 'floor'
          ? 'Floor detected — tap to place'
          : 'Wall detected — tap to place';
        break;
      }
    }
    if (!reticle3d.visible && placed.length === 0) {
      infoEl.textContent = 'Move phone slowly over a surface...';
    }
  }

  // Three.js (xr.enabled) handles XR framebuffer internally
  renderer.render(scene, camera);
}
</script>
</body>
</html>"""


@app.get("/ar-viewer", response_class=HTMLResponse)
async def ar_viewer(request: Request):
    return HTMLResponse(content=AR_VIEWER_HTML)


AR_CV_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no"/>
<title>ARIGroup AR</title>
<script src="https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.147.0/examples/js/loaders/GLTFLoader.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:100%;height:100%;overflow:hidden;background:#000;font-family:system-ui,sans-serif}
#cam{position:fixed;inset:0;width:100%;height:100%;object-fit:cover;z-index:0}
#cvs{position:fixed;inset:0;z-index:1;pointer-events:none}
#reticle{
  position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);
  width:68px;height:68px;border-radius:50%;
  border:3px solid rgba(255,255,255,0.6);
  z-index:2;pointer-events:none;display:none;
  transition:border-color .2s,box-shadow .2s;
}
#reticle.on{border-color:#fff;box-shadow:0 0 18px rgba(255,255,255,.8)}
#ui{
  position:fixed;top:0;left:0;right:0;z-index:10;
  padding:14px 16px 12px;background:rgba(0,0,0,.75);
  backdrop-filter:blur(8px);display:flex;flex-direction:column;gap:8px;
}
#row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
#status{font-size:13px;color:#ccc;min-height:18px}
#cv-bar{height:3px;background:#333;border-radius:2px;overflow:hidden;display:none}
#cv-fill{height:100%;width:0%;background:#e37400;transition:width .3s}
.btn{padding:10px 18px;border:none;border-radius:10px;font:700 13px system-ui;cursor:pointer}
.pri{background:#e37400;color:#fff}
.sec{background:rgba(255,255,255,.15);color:#fff;display:none}
#tip{position:fixed;bottom:32px;left:50%;transform:translateX(-50%);
  background:rgba(0,0,0,.7);color:#fff;padding:10px 20px;
  border-radius:20px;font-size:13px;white-space:nowrap;z-index:10;pointer-events:none;display:none}
</style>
</head>
<body>
<video id="cam" autoplay playsinline muted></video>
<canvas id="cvs"></canvas>
<div id="reticle"></div>
<div id="ui">
  <div id="row">
    <button class="btn pri" id="startBtn">Start Camera</button>
    <label class="btn sec" id="loadLbl">Load GLB<input type="file" accept=".glb" id="filePick" hidden/></label>
    <button class="btn sec" id="resetBtn">Reset</button>
  </div>
  <div id="cv-bar"><div id="cv-fill"></div></div>
  <div id="status">Tap Start Camera to begin</div>
</div>
<div id="tip"></div>

<script>
var cam=document.getElementById('cam'),cvs=document.getElementById('cvs');
var reticleEl=document.getElementById('reticle'),status=document.getElementById('status');
var startBtn=document.getElementById('startBtn'),loadLbl=document.getElementById('loadLbl');
var resetBtn=document.getElementById('resetBtn'),tip=document.getElementById('tip');
var cvBar=document.getElementById('cv-bar'),cvFill=document.getElementById('cv-fill');

var renderer=new THREE.WebGLRenderer({canvas:cvs,alpha:true,antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
renderer.setClearColor(0,0);
var scene=new THREE.Scene();
var camera=new THREE.PerspectiveCamera(60,innerWidth/innerHeight,0.01,100);
camera.position.set(0,1.5,0);
scene.add(new THREE.HemisphereLight(0xffffff,0x444444,2.5));
var sun=new THREE.DirectionalLight(0xffffff,2);sun.position.set(2,6,3);scene.add(sun);
var reticle3d=new THREE.Mesh(
  new THREE.RingGeometry(0.08,0.1,32).rotateX(-Math.PI/2),
  new THREE.MeshBasicMaterial({color:0xffffff,side:THREE.DoubleSide})
);
reticle3d.visible=false;scene.add(reticle3d);

var modelTemplate=null,placedModel=null,placed=false,camStarted=false;
var surfaceConfidence=0,cvReady=false;

// Device orientation -> camera
var euler=new THREE.Euler(0,0,0,'YXZ');
var dQ=new THREE.Quaternion(),sQ=new THREE.Quaternion(-Math.sqrt(.5),0,0,Math.sqrt(.5));
window.addEventListener('deviceorientation',function(e){
  if(e.alpha==null)return;
  euler.set(THREE.MathUtils.degToRad(e.beta),THREE.MathUtils.degToRad(e.alpha),-THREE.MathUtils.degToRad(e.gamma));
  dQ.setFromEuler(euler);camera.quaternion.copy(dQ).multiply(sQ);
},true);

var raycaster=new THREE.Raycaster(),floorPlane=new THREE.Plane(new THREE.Vector3(0,1,0),0);
var rPos=new THREE.Vector3(),sc=new THREE.Vector2(0,0);
function updateReticle(){
  raycaster.setFromCamera(sc,camera);
  if(raycaster.ray.intersectPlane(floorPlane,rPos)){
    reticle3d.position.copy(rPos);
    reticle3d.visible=!placed;
    var on=!cvReady||surfaceConfidence>0.4;
    reticleEl.classList.toggle('on',on);
  }
}

// OpenCV surface detection
var cv_=null,tracker=null,procCanvas=document.createElement('canvas');
var procCtx=procCanvas.getContext('2d',{willReadFrequently:true});
var prevGray=null,prevPts=null,tracking=false,procBusy=false;

function initTracker(w,h){
  if(prevGray)prevGray.delete();if(prevPts)prevPts.delete();
  prevGray=new cv_.Mat(h,w,cv_.CV_8UC1);
  prevPts=new cv_.Mat();tracking=false;
}

function processFrame(){
  if(!cam.videoWidth||procBusy){requestAnimationFrame(processFrame);return;}
  procBusy=true;
  var W=320,H=Math.round(320*cam.videoHeight/cam.videoWidth);
  if(procCanvas.width!==W||procCanvas.height!==H){procCanvas.width=W;procCanvas.height=H;initTracker(W,H);}
  procCtx.drawImage(cam,0,0,W,H);
  var frame=cv_.imread(procCanvas);
  try{
    var gray=new cv_.Mat();
    cv_.cvtColor(frame,gray,cv_.COLOR_RGBA2GRAY);
    if(!tracking||prevPts.rows<20){
      var corners=new cv_.Mat();
      cv_.goodFeaturesToTrack(gray,corners,200,0.01,8);
      gray.copyTo(prevGray);corners.copyTo(prevPts);
      tracking=corners.rows>=20;surfaceConfidence=0;corners.delete();gray.delete();
    } else {
      var nextPts=new cv_.Mat(),st=new cv_.Mat(),err=new cv_.Mat();
      cv_.calcOpticalFlowPyrLK(prevGray,gray,prevPts,nextPts,st,err,new cv_.Size(21,21),3);
      var od=prevPts.data32F,nd=nextPts.data32F,sd=st.data;
      var vOld=[],vNew=[];
      for(var i=0;i<st.rows;i++){
        if(!sd[i])continue;
        var x=nd[i*2],y=nd[i*2+1];
        if(x<0||y<0||x>=W||y>=H)continue;
        vOld.push([od[i*2],od[i*2+1]]);vNew.push([x,y]);
      }
      var cnt=vNew.length;surfaceConfidence=Math.min(1,cnt/80);
      if(cnt>=12&&vOld.length>=12){
        var src=cv_.matFromArray(vOld.length,1,cv_.CV_32FC2,vOld.flat());
        var dst=cv_.matFromArray(vNew.length,1,cv_.CV_32FC2,vNew.flat());
        var mask=new cv_.Mat();
        var H_=cv_.findHomography(src,dst,cv_.RANSAC,3,mask);
        var inliers=0;
        for(var j=0;j<mask.rows;j++)if(mask.data[j])inliers++;
        surfaceConfidence=inliers/vOld.length;
        H_.delete();mask.delete();src.delete();dst.delete();
      }
      var rep=new cv_.Mat();
      if(cnt<30){cv_.goodFeaturesToTrack(gray,rep,200,0.01,8);}
      else{rep.create(cnt,1,cv_.CV_32FC2);for(var k=0;k<cnt;k++){rep.data32F[k*2]=vNew[k][0];rep.data32F[k*2+1]=vNew[k][1];}}
      gray.copyTo(prevGray);prevPts.delete();prevPts=rep;
      tracking=cnt>=10;nextPts.delete();st.delete();err.delete();gray.delete();
      if(tracking){
        var conf=Math.round(surfaceConfidence*100);
        if(surfaceConfidence>0.5)status.textContent='Surface detected ('+conf+'%) — tap to place';
        else status.textContent='Scanning… ('+conf+'%)';
      } else {status.textContent='Searching for surface…';}
    }
  }finally{frame.delete();procBusy=false;}
  setTimeout(function(){requestAnimationFrame(processFrame);},80);
}

function loadCV(){
  status.textContent='Loading computer vision…';cvBar.style.display='block';
  var t=0,prog=setInterval(function(){t+=3;cvFill.style.width=Math.min(t,90)+'%';},300);
  var s=document.createElement('script');
  s.src='https://docs.opencv.org/4.9.0/opencv.js';
  s.async=true;
  s.onload=function(){
    clearInterval(prog);cvFill.style.width='100%';
    setTimeout(function(){cvBar.style.display='none';},400);
    var wait=setInterval(function(){
      if(typeof cv!=='undefined'&&cv.Mat){
        clearInterval(wait);cv_=cv;cvReady=true;
        status.textContent='Computer vision ready — point at floor';
        requestAnimationFrame(processFrame);
      }
    },100);
  };
  s.onerror=function(){clearInterval(prog);cvBar.style.display='none';cvReady=true;status.textContent='CV unavailable — using gyro placement';};
  document.head.appendChild(s);
}

// Model loading
var glLoader=new THREE.GLTFLoader();
var DEFAULT='https://arigroup-web.vercel.app/models/astronaut.glb';
function loadModel(url,buf){
  status.textContent='Loading model…';
  var done=function(gltf){
    var obj=gltf.scene;
    var box=new THREE.Box3().setFromObject(obj);
    var sz=box.getSize(new THREE.Vector3()),mx=Math.max(sz.x,sz.y,sz.z);
    if(mx>0){var k=0.4/mx;obj.scale.setScalar(k);var c=box.getCenter(new THREE.Vector3());obj.position.x-=c.x*k;obj.position.z-=c.z*k;obj.position.y-=box.min.y*k;}
    modelTemplate=obj;status.textContent='Point at floor — tap to place';
  };
  if(buf)glLoader.parse(buf,'',done,function(){status.textContent='Model load failed';});
  else glLoader.load(url,done,null,function(){status.textContent='Model load failed';});
}
document.getElementById('filePick').addEventListener('change',function(e){
  var f=e.target.files[0];if(!f)return;
  var r=new FileReader();r.onload=function(ev){loadModel(null,ev.target.result);};r.readAsArrayBuffer(f);
});

startBtn.addEventListener('click',function(){
  if(camStarted)return;camStarted=true;startBtn.disabled=true;startBtn.textContent='Starting…';
  navigator.mediaDevices.getUserMedia({
    video:{facingMode:{ideal:'environment'},width:{ideal:1280},height:{ideal:720}},audio:false
  }).then(function(s){cam.srcObject=s;return cam.play();}).then(function(){
    reticleEl.style.display='block';loadLbl.style.display='inline-block';resetBtn.style.display='inline-block';startBtn.style.display='none';
    if(typeof DeviceOrientationEvent!=='undefined'&&typeof DeviceOrientationEvent.requestPermission==='function')
      DeviceOrientationEvent.requestPermission().catch(function(){});
    var model=new URLSearchParams(location.search).get('model')||DEFAULT;
    loadModel(model,null);
    loadCV();
    showTip('Point at floor and tap to place');
  }).catch(function(e){status.textContent='Camera error: '+e.message;startBtn.disabled=false;startBtn.textContent='Start Camera';camStarted=false;});
});

// Touch
cvs.style.pointerEvents='auto';
var ts={x:0,y:0,t:0},pinchD=0,rotA=0;
cvs.addEventListener('touchstart',function(e){
  e.preventDefault();
  if(e.touches.length===1){ts={x:e.touches[0].clientX,y:e.touches[0].clientY,t:Date.now()};}
  else if(e.touches.length===2&&placedModel){
    var dx=e.touches[0].clientX-e.touches[1].clientX,dy=e.touches[0].clientY-e.touches[1].clientY;
    pinchD=Math.sqrt(dx*dx+dy*dy);rotA=Math.atan2(dy,dx);
  }
},{passive:false});
cvs.addEventListener('touchmove',function(e){
  e.preventDefault();
  if(!placedModel)return;
  if(e.touches.length===1){
    var nx=(e.touches[0].clientX/innerWidth)*2-1,ny=-(e.touches[0].clientY/innerHeight)*2+1;
    raycaster.setFromCamera(new THREE.Vector2(nx,ny),camera);
    var p=new THREE.Vector3();if(raycaster.ray.intersectPlane(floorPlane,p)){placedModel.position.x=p.x;placedModel.position.z=p.z;}
  }else if(e.touches.length===2){
    var dx=e.touches[0].clientX-e.touches[1].clientX,dy=e.touches[0].clientY-e.touches[1].clientY;
    var d=Math.sqrt(dx*dx+dy*dy),a=Math.atan2(dy,dx);
    var bs=placedModel.userData.bs||1;
    placedModel.scale.setScalar(bs*(d/pinchD));
    placedModel.rotation.y+=a-rotA;rotA=a;
  }
},{passive:false});
cvs.addEventListener('touchend',function(e){
  e.preventDefault();
  if(!placed&&modelTemplate&&e.changedTouches.length===1){
    var dt=Date.now()-ts.t,dx=Math.abs(e.changedTouches[0].clientX-ts.x),dy=Math.abs(e.changedTouches[0].clientY-ts.y);
    if(dt<300&&dx<12&&dy<12){
      placed=true;placedModel=modelTemplate.clone();
      placedModel.position.copy(reticle3d.position);placedModel.userData.bs=placedModel.scale.x;
      scene.add(placedModel);reticle3d.visible=false;reticleEl.style.display='none';
      status.textContent='Drag · Pinch to scale · Twist to rotate';showTip('Drag to move · Pinch to scale · Twist to rotate');
    }
  }else if(placedModel&&e.touches.length===0){placedModel.userData.bs=placedModel.scale.x;pinchD=0;}
},{passive:false});

resetBtn.addEventListener('click',function(){
  if(placedModel){scene.remove(placedModel);placedModel=null;}
  placed=false;reticle3d.visible=true;reticleEl.style.display='block';
  status.textContent='Point at floor — tap to place';surfaceConfidence=0;
});

function showTip(m){tip.textContent=m;tip.style.display='block';clearTimeout(tip._t);tip._t=setTimeout(function(){tip.style.display='none';},3500);}

function resize(){camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);}
resize();window.addEventListener('resize',resize);
(function loop(){requestAnimationFrame(loop);if(camStarted)updateReticle();renderer.render(scene,camera);})();
</script>
</body>
</html>"""


@app.get("/ar-cv", response_class=HTMLResponse)
async def ar_cv(request: Request):
    return HTMLResponse(content=AR_CV_HTML)


AR_ANDROID_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>ARIGroup AR</title>
<script type="module" src="https://unpkg.com/@google/model-viewer@3.5.0/dist/model-viewer.min.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:100%;height:100%;background:#111;font-family:system-ui,sans-serif;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center}
model-viewer{width:100vw;height:100vh;--poster-color:#111}
#hint{position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,.7);padding:10px 20px;border-radius:20px;font-size:13px;pointer-events:none}
</style>
</head>
<body>
<model-viewer
  id="mv"
  src="{model_url}"
  ar
  ar-modes="scene-viewer webxr"
  camera-controls
  auto-rotate
  shadow-intensity="1"
  ar-button-slot="none"
  style="width:100vw;height:100vh">
  <button slot="ar-button" style="
    position:absolute;bottom:24px;left:50%;transform:translateX(-50%);
    background:#e37400;color:#fff;border:none;border-radius:12px;
    padding:14px 40px;font:700 16px sans-serif;cursor:pointer;
    box-shadow:0 4px 16px rgba(0,0,0,.4)">
    View in AR
  </button>
</model-viewer>
<div id="hint">Tap "View in AR" to place in your space</div>
</body>
</html>"""

AR_IOS_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>ARIGroup AR</title>
<script type="module" src="https://unpkg.com/@google/model-viewer@3.5.0/dist/model-viewer.min.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:100%;height:100%;background:#111;font-family:system-ui,sans-serif;color:#fff}
model-viewer{width:100vw;height:100vh;--poster-color:#111}
#note{position:fixed;top:0;left:0;right:0;background:rgba(0,0,0,.8);text-align:center;padding:12px 16px;font-size:13px;color:#aaa}
</style>
</head>
<body>
<div id="note">3D preview — AR Quick Look requires a USDZ model</div>
<model-viewer
  id="mv"
  src="{model_url}"
  ios-src="{usdz_url}"
  ar
  ar-modes="quick-look"
  camera-controls
  auto-rotate
  shadow-intensity="1"
  style="width:100vw;height:100vh">
  <button slot="ar-button" style="
    position:absolute;bottom:24px;left:50%;transform:translateX(-50%);
    background:#e37400;color:#fff;border:none;border-radius:12px;
    padding:14px 40px;font:700 16px sans-serif;cursor:pointer;
    box-shadow:0 4px 16px rgba(0,0,0,.4)">
    View in AR
  </button>
</model-viewer>
</body>
</html>"""


@app.get("/ar-android", response_class=HTMLResponse)
async def ar_android(request: Request, model: str = "https://arigroup-web.vercel.app/models/astronaut.glb"):
    html = AR_ANDROID_HTML.replace("{model_url}", model)
    return HTMLResponse(content=html)


@app.get("/ar-ios", response_class=HTMLResponse)
async def ar_ios(request: Request,
                 model: str = "https://arigroup-web.vercel.app/models/astronaut.glb",
                 usdz: str = ""):
    html = AR_IOS_HTML.replace("{model_url}", model).replace("{usdz_url}", usdz)
    return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
