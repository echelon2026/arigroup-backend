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
#reticle.on{border-color:#e37400;box-shadow:0 0 18px rgba(227,116,0,.8)}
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
#dbg{position:fixed;bottom:80px;left:12px;z-index:10;
  font:11px monospace;color:rgba(255,255,255,.55);pointer-events:none;display:none;
  background:rgba(0,0,0,.4);padding:6px 8px;border-radius:6px;line-height:1.6}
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
    <button class="btn sec" id="dbgBtn" style="font-size:11px;padding:8px 12px">Debug</button>
  </div>
  <div id="cv-bar"><div id="cv-fill"></div></div>
  <div id="status">Tap Start Camera to begin</div>
</div>
<div id="tip"></div>
<div id="dbg"></div>

<script>
/* =====================================================================
 * WORLD-ANCHORED AR VIEWER
 * Camera rotation  : DeviceOrientationEvent (gyroscope) — reliable
 * Camera translation: rotation-compensated optical flow + floor depth
 * Model placement  : world coordinates — stays fixed as camera moves
 * ===================================================================== */

var cam     = document.getElementById('cam');
var cvs     = document.getElementById('cvs');
var reticleEl = document.getElementById('reticle');
var status  = document.getElementById('status');
var startBtn = document.getElementById('startBtn');
var loadLbl  = document.getElementById('loadLbl');
var resetBtn = document.getElementById('resetBtn');
var dbgBtn   = document.getElementById('dbgBtn');
var tip      = document.getElementById('tip');
var dbg      = document.getElementById('dbg');
var cvBar    = document.getElementById('cv-bar');
var cvFill   = document.getElementById('cv-fill');

// ── THREE.JS ──────────────────────────────────────────────────────────
var renderer = new THREE.WebGLRenderer({canvas:cvs, alpha:true, antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setClearColor(0, 0);

var scene  = new THREE.Scene();
var camera = new THREE.PerspectiveCamera(60, innerWidth/innerHeight, 0.01, 100);

scene.add(new THREE.HemisphereLight(0xffffff, 0x444444, 2.5));
var sun = new THREE.DirectionalLight(0xffffff, 2);
sun.position.set(2, 6, 3);
scene.add(sun);

var reticle3d = new THREE.Mesh(
  new THREE.RingGeometry(0.08, 0.1, 32).rotateX(-Math.PI/2),
  new THREE.MeshBasicMaterial({color: 0xe37400, side: THREE.DoubleSide})
);
reticle3d.visible = false;
scene.add(reticle3d);

// ── CAMERA WORLD POSE ─────────────────────────────────────────────────
// camPos : camera position in world space (metres)
// camQuat: camera orientation in world space (from gyro)
var CAMERA_HEIGHT = 1.5;   // metres above floor — typical eye height
var camPos  = new THREE.Vector3(0, CAMERA_HEIGHT, 0);
var camQuat = new THREE.Quaternion();

// Sync tracked pose to the Three.js camera so the raycaster works normally
function updateCameraMatrix() {
  camera.position.copy(camPos);
  camera.quaternion.copy(camQuat);
}
// Initialise to eye height
camera.position.set(0, CAMERA_HEIGHT, 0);

// ── GYROSCOPE → CAMERA ROTATION ──────────────────────────────────────
var euler  = new THREE.Euler(0, 0, 0, 'YXZ');
var dQ     = new THREE.Quaternion();
var sQ     = new THREE.Quaternion(-Math.sqrt(0.5), 0, 0, Math.sqrt(0.5));
// Keep previous euler angles for per-frame delta (rotation compensation)
var prevAlpha = 0, prevBeta = 90, prevGamma = 0;
var currAlpha = 0, currBeta  = 90, currGamma = 0;
var gyroReady = false;

var MODE = new URLSearchParams(location.search).get('mode') === 'b' ? 'B' : 'A';

if (MODE === 'A') {
  // A: Absolute orientation — alpha comes from magnetometer/compass
  window.addEventListener('deviceorientation', function(e) {
    if (e.alpha == null) return;
    currAlpha = e.alpha; currBeta = e.beta; currGamma = e.gamma;
    euler.set(THREE.MathUtils.degToRad(e.beta), THREE.MathUtils.degToRad(e.alpha), -THREE.MathUtils.degToRad(e.gamma));
    dQ.setFromEuler(euler);
    camQuat.copy(dQ).multiply(sQ);
    gyroReady = true;
    updateCameraMatrix();
  }, true);
} else {
  // B: Compass used ONCE for initial alignment; gyroscope (rotationRate) integrates
  //    all subsequent rotation — no magnetometer drift after the first frame.
  var relQuat = new THREE.Quaternion();
  var dQ_m    = new THREE.Quaternion();
  var voRot   = new THREE.Quaternion(); // rotation accumulated per VO frame
  var omegaV  = new THREE.Vector3();
  var initB   = false, lastMotionT = null;
  window.addEventListener('deviceorientation', function(e) {
    if (initB || e.alpha == null) return;
    currAlpha = e.alpha; currBeta = e.beta; currGamma = e.gamma;
    euler.set(THREE.MathUtils.degToRad(e.beta), THREE.MathUtils.degToRad(e.alpha), -THREE.MathUtils.degToRad(e.gamma));
    dQ.setFromEuler(euler); relQuat.copy(dQ);
    initB = true; gyroReady = true;
    camQuat.copy(relQuat).multiply(sQ); updateCameraMatrix();
  }, true);
  if (typeof DeviceMotionEvent !== 'undefined' && typeof DeviceMotionEvent.requestPermission === 'function') {
    DeviceMotionEvent.requestPermission().catch(function(){});
  }
  window.addEventListener('devicemotion', function(e) {
    if (!initB) return;
    var now = performance.now(); var rr = e.rotationRate;
    if (!rr || rr.alpha == null) return;
    if (!lastMotionT) { lastMotionT = now; return; }
    var dt = Math.min((now - lastMotionT) / 1000, 0.05); lastMotionT = now;
    var ox = THREE.MathUtils.degToRad(rr.beta)  * dt;
    var oy = THREE.MathUtils.degToRad(rr.gamma) * dt;
    var oz = THREE.MathUtils.degToRad(rr.alpha) * dt;
    var ang = Math.sqrt(ox*ox + oy*oy + oz*oz);
    if (ang > 1e-6) {
      omegaV.set(ox, oy, oz).multiplyScalar(1/ang);
      dQ_m.setFromAxisAngle(omegaV, ang);
      relQuat.multiply(dQ_m).normalize();
      voRot.multiply(dQ_m);
    }
    camQuat.copy(relQuat).multiply(sQ); updateCameraMatrix();
  }, true);
}

// ── FLOOR PLANE RAYCASTER ────────────────────────────────────────────
var raycaster   = new THREE.Raycaster();
var floorPlane  = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0); // y = 0
var rPos        = new THREE.Vector3();
var sc          = new THREE.Vector2(0, 0);
var surfaceConf = 0;
var cvReady     = false;

function getFloorDepth() {
  raycaster.setFromCamera(sc, camera);
  var hit = new THREE.Vector3();
  if (raycaster.ray.intersectPlane(floorPlane, hit)) {
    return hit.distanceTo(camPos);
  }
  return null;
}

function updateReticle() {
  raycaster.setFromCamera(sc, camera);
  if (raycaster.ray.intersectPlane(floorPlane, rPos)) {
    reticle3d.position.copy(rPos);
    reticle3d.visible = !placed;
    reticleEl.classList.toggle('on', !cvReady || surfaceConf > 0.4);
  }
}

// ── OPTICAL FLOW TRANSLATION ──────────────────────────────────────────
// When the camera physically moves, floor features shift in the image.
// We subtract the ROTATIONAL component (from gyro delta) to isolate
// the TRANSLATIONAL component, then convert pixels → metres using
// the floor depth from the raycaster.
var cv_       = null;
var procCanvas = document.createElement('canvas');
var procCtx   = procCanvas.getContext('2d', {willReadFrequently: true});
var prevGray  = null;
var prevPts   = null;
var procBusy  = false;
var focal     = 0;    // estimated focal length in pixels
var dbgFeats  = 0;
var dbgFlow   = {x: 0, y: 0};
var dbgDepth  = 0;
var showDbg   = false;

dbgBtn.addEventListener('click', function() {
  showDbg = !showDbg;
  dbg.style.display = showDbg ? 'block' : 'none';
});

function medianOfFlows(arr, axis) {
  var vals = arr.map(function(f) { return f[axis]; });
  vals.sort(function(a, b) { return a - b; });
  return vals[Math.floor(vals.length / 2)];
}

function runVO() {
  if (!cam.videoWidth || procBusy || !cvReady) {
    setTimeout(function() { requestAnimationFrame(runVO); }, 60);
    return;
  }
  procBusy = true;

  var W = 320;
  var H = Math.round(W * cam.videoHeight / cam.videoWidth);

  if (procCanvas.width !== W || procCanvas.height !== H) {
    procCanvas.width  = W;
    procCanvas.height = H;
    // Focal length from assumed 65° horizontal FOV
    focal = W / (2 * Math.tan(65 * Math.PI / 360));
    if (prevGray) { prevGray.delete(); prevGray = null; }
    if (prevPts)  { prevPts.delete();  prevPts  = null; }
  }

  procCtx.drawImage(cam, 0, 0, W, H);
  var frame = cv_.imread(procCanvas);

  try {
    var gray = new cv_.Mat();
    cv_.cvtColor(frame, gray, cv_.COLOR_RGBA2GRAY);

    // ── INITIALISE: detect first feature set ─────────────────────────
    if (!prevGray || !prevPts || prevPts.rows < 15) {
      var corners = new cv_.Mat();
      cv_.goodFeaturesToTrack(gray, corners, 300, 0.01, 7);
      if (prevGray) prevGray.delete();
      if (prevPts)  prevPts.delete();
      prevGray = gray.clone();
      prevPts  = corners.clone();
      surfaceConf = corners.rows / 300;
      corners.delete();
      gray.delete();
      prevAlpha = currAlpha; prevBeta = currBeta; prevGamma = currGamma;
      procBusy = false;
      setTimeout(function() { requestAnimationFrame(runVO); }, 60);
      return;
    }

    // ── TRACK FEATURES ───────────────────────────────────────────────
    var next = new cv_.Mat();
    var stMat = new cv_.Mat();
    var errMat = new cv_.Mat();

    cv_.calcOpticalFlowPyrLK(
      prevGray, gray, prevPts, next, stMat, errMat,
      new cv_.Size(21, 21), 3,
      new cv_.TermCriteria(
        cv_.TERM_CRITERIA_EPS | cv_.TERM_CRITERIA_COUNT, 30, 0.01
      )
    );

    var sd = stMat.data;
    var od = prevPts.data32F;
    var nd = next.data32F;
    var flows = [];
    var validNew = [];

    for (var i = 0; i < stMat.rows; i++) {
      if (!sd[i]) continue;
      var nx = nd[i*2], ny = nd[i*2+1];
      if (nx < 2 || ny < 2 || nx >= W-2 || ny >= H-2) continue;
      var fx = nx - od[i*2];
      var fy = ny - od[i*2+1];
      // Reject extreme flows (blur / scene cut)
      if (Math.hypot(fx, fy) > 25) continue;
      flows.push([fx, fy]);
      validNew.push([nx, ny]);
    }

    surfaceConf = Math.min(1, validNew.length / 100);

    // ── ROTATION-COMPENSATED TRANSLATION ─────────────────────────────
    if (flows.length >= 10 && focal > 0) {
      // Rotation-compensated flow: subtract expected pixel shift from device rotation
      var rotFlowX, rotFlowY;
      if (MODE === 'B') {
        var eV = new THREE.Euler().setFromQuaternion(voRot, 'YXZ');
        rotFlowX = -focal * eV.y;
        rotFlowY = -focal * eV.x;
        voRot.identity();
      } else {
        var dA = currAlpha - prevAlpha;
        if (dA >  180) dA -= 360;
        if (dA < -180) dA += 360;
        var dB = currBeta - prevBeta;
        rotFlowX = -focal * THREE.MathUtils.degToRad(dA);
        rotFlowY = -focal * THREE.MathUtils.degToRad(dB);
      }

      // Median raw flow minus rotational component = translational flow
      var rawX = medianOfFlows(flows, 0);
      var rawY = medianOfFlows(flows, 1);
      var transX = rawX - rotFlowX;
      var transY = rawY - rotFlowY;

      dbgFlow.x = transX; dbgFlow.y = transY;

      var depth = getFloorDepth();
      dbgDepth = depth ? depth : 0;

      // Only translate camera BEFORE placement — once model is placed,
      // camera position is locked and only gyro rotation changes.
      // This keeps the model perfectly anchored while you pivot to view all sides.
      if (!placed && depth && depth > 0.2 && depth < 12 && focal > 0) {
        var scale = depth / focal;
        var cam_dx = -transX * scale * 0.28;
        var cam_dz = -transY * scale * 0.18;

        var camRight = new THREE.Vector3(1, 0, 0).applyQuaternion(camQuat);
        camRight.y = 0;
        if (camRight.length() > 0.001) camRight.normalize();

        var camFwd = new THREE.Vector3(0, 0, -1).applyQuaternion(camQuat);
        camFwd.y = 0;
        if (camFwd.length() > 0.001) camFwd.normalize();

        camPos.addScaledVector(camRight, cam_dx);
        camPos.addScaledVector(camFwd,   cam_dz);
        camPos.y = CAMERA_HEIGHT;
        updateCameraMatrix();
      }
    }

    // Record gyro state for next frame delta (mode A only — B tracks via voRot)
    if (MODE === 'A') { prevAlpha = currAlpha; prevBeta = currBeta; prevGamma = currGamma; }

    // ── REPLENISH FEATURES ───────────────────────────────────────────
    if (validNew.length < 60) {
      var rep = new cv_.Mat();
      cv_.goodFeaturesToTrack(gray, rep, 300, 0.01, 7);
      for (var j = 0; j < rep.rows; j++) {
        if (validNew.length >= 300) break;
        var rx = rep.data32F[j*2], ry = rep.data32F[j*2+1];
        var close = false;
        for (var k = 0; k < validNew.length; k++) {
          if (Math.hypot(validNew[k][0]-rx, validNew[k][1]-ry) < 10) { close=true; break; }
        }
        if (!close) validNew.push([rx, ry]);
      }
      rep.delete();
    }

    dbgFeats = validNew.length;

    // Build next-frame point mat
    var newMat = new cv_.Mat(validNew.length, 1, cv_.CV_32FC2);
    for (var m = 0; m < validNew.length; m++) {
      newMat.data32F[m*2]   = validNew[m][0];
      newMat.data32F[m*2+1] = validNew[m][1];
    }

    prevGray.delete(); prevPts.delete();
    prevGray = gray.clone();
    prevPts  = newMat;

    next.delete(); stMat.delete(); errMat.delete(); gray.delete();

    // Status text
    if (placed) {
      status.textContent = 'Rotate phone to view all sides';
    } else if (surfaceConf > 0.4) {
      status.textContent = 'Surface detected — tap to place';
    } else {
      status.textContent = 'Scanning… (' + Math.round(surfaceConf*100) + '%)';
    }

    // Debug overlay
    if (showDbg) {
      dbg.textContent =
        'feats: ' + dbgFeats +
        '  flow: ' + dbgFlow.x.toFixed(1) + ',' + dbgFlow.y.toFixed(1) +
        '  depth: ' + dbgDepth.toFixed(2) + 'm' +
        '  pos: ' + camPos.x.toFixed(2) + ',' + camPos.z.toFixed(2);
    }

  } catch(e) {
    if (prevGray) { prevGray.delete(); prevGray = null; }
    if (prevPts)  { prevPts.delete();  prevPts  = null; }
  } finally {
    frame.delete();
    procBusy = false;
  }

  setTimeout(function() { requestAnimationFrame(runVO); }, 60);
}

function loadCV() {
  status.textContent = 'Camera ready — loading surface detection…';
  cvBar.style.display = 'block';
  var t = 0;
  var prog = setInterval(function() { t += 3; cvFill.style.width = Math.min(t, 90) + '%'; }, 300);
  var s = document.createElement('script');
  s.src = 'https://docs.opencv.org/4.9.0/opencv.js';
  s.async = true;
  s.onload = function() {
    clearInterval(prog); cvFill.style.width = '100%';
    setTimeout(function() { cvBar.style.display = 'none'; }, 400);
    var wait = setInterval(function() {
      if (typeof cv !== 'undefined' && cv.Mat) {
        clearInterval(wait);
        cv_ = cv; cvReady = true;
        status.textContent = 'Point at floor — tap to place';
        requestAnimationFrame(runVO);
      }
    }, 100);
  };
  s.onerror = function() {
    clearInterval(prog); cvBar.style.display = 'none';
    cvReady = true;
    status.textContent = 'CV unavailable — gyro mode active';
  };
  document.head.appendChild(s);
}

// ── MODEL LOADING ─────────────────────────────────────────────────────
var glLoader = new THREE.GLTFLoader();
var DEFAULT  = 'https://arigroup-web.vercel.app/models/astronaut.glb';
var modelTemplate = null, placedModel = null, placed = false, camStarted = false;

function loadModel(url, buf) {
  status.textContent = 'Loading model…';
  var done = function(gltf) {
    var obj = gltf.scene;
    var box = new THREE.Box3().setFromObject(obj);
    var sz  = box.getSize(new THREE.Vector3());
    var mx  = Math.max(sz.x, sz.y, sz.z);
    if (mx > 0) {
      var k = 0.4 / mx;
      obj.scale.setScalar(k);
      var c = box.getCenter(new THREE.Vector3());
      obj.position.x -= c.x * k;
      obj.position.z -= c.z * k;
      obj.position.y -= box.min.y * k;
    }
    modelTemplate = obj;
    if (!cvReady) status.textContent = 'Model ready — loading surface detection…';
    else          status.textContent = 'Point at floor — tap to place';
  };
  if (buf) glLoader.parse(buf, '', done, function() { status.textContent = 'Model load failed'; });
  else     glLoader.load(url, done, null, function() { status.textContent = 'Model load failed'; });
}

document.getElementById('filePick').addEventListener('change', function(e) {
  var f = e.target.files[0]; if (!f) return;
  var r = new FileReader();
  r.onload = function(ev) { loadModel(null, ev.target.result); };
  r.readAsArrayBuffer(f);
});

// ── CAMERA START ──────────────────────────────────────────────────────
startBtn.addEventListener('click', function() {
  if (camStarted) return;
  camStarted = true;
  startBtn.disabled = true;
  startBtn.textContent = 'Starting…';

  navigator.mediaDevices.getUserMedia({
    video: { facingMode: {ideal:'environment'}, width:{ideal:1280}, height:{ideal:720} },
    audio: false
  }).then(function(stream) {
    cam.srcObject = stream;
    return cam.play();
  }).then(function() {
    reticleEl.style.display = 'block';
    loadLbl.style.display   = 'inline-block';
    resetBtn.style.display  = 'inline-block';
    dbgBtn.style.display    = 'inline-block';
    startBtn.style.display  = 'none';

    if (typeof DeviceOrientationEvent !== 'undefined' &&
        typeof DeviceOrientationEvent.requestPermission === 'function') {
      DeviceOrientationEvent.requestPermission().catch(function(){});
    }

    var model = new URLSearchParams(location.search).get('model') || DEFAULT;
    loadModel(model, null);
    loadCV();
    showTip('Point at floor and tap to place');
  }).catch(function(err) {
    status.textContent = 'Camera error: ' + err.message;
    startBtn.disabled  = false;
    startBtn.textContent = 'Start Camera';
    camStarted = false;
  });
});

// ── TOUCH INTERACTIONS ────────────────────────────────────────────────
cvs.style.pointerEvents = 'auto';
var ts = {x:0, y:0, t:0}, pinchD = 0, rotA = 0;

cvs.addEventListener('touchstart', function(e) {
  e.preventDefault();
  if (e.touches.length === 1) {
    ts = {x: e.touches[0].clientX, y: e.touches[0].clientY, t: Date.now()};
  } else if (e.touches.length === 2 && placedModel) {
    var dx = e.touches[0].clientX - e.touches[1].clientX;
    var dy = e.touches[0].clientY - e.touches[1].clientY;
    pinchD = Math.sqrt(dx*dx + dy*dy);
    rotA   = Math.atan2(dy, dx);
  }
}, {passive: false});

cvs.addEventListener('touchmove', function(e) {
  e.preventDefault();
  if (!placedModel) return;
  if (e.touches.length === 1) {
    var nx = (e.touches[0].clientX / innerWidth) * 2 - 1;
    var ny = -(e.touches[0].clientY / innerHeight) * 2 + 1;
    raycaster.setFromCamera(new THREE.Vector2(nx, ny), camera);
    var p = new THREE.Vector3();
    if (raycaster.ray.intersectPlane(floorPlane, p)) {
      placedModel.position.x = p.x;
      placedModel.position.z = p.z;
    }
  } else if (e.touches.length === 2) {
    var dx = e.touches[0].clientX - e.touches[1].clientX;
    var dy = e.touches[0].clientY - e.touches[1].clientY;
    var d  = Math.sqrt(dx*dx + dy*dy);
    var a  = Math.atan2(dy, dx);
    var bs = placedModel.userData.bs || 1;
    placedModel.scale.setScalar(bs * (d / pinchD));
    placedModel.rotation.y += a - rotA;
    rotA = a;
  }
}, {passive: false});

cvs.addEventListener('touchend', function(e) {
  e.preventDefault();
  if (!placed && modelTemplate && e.changedTouches.length === 1) {
    var dt = Date.now() - ts.t;
    var dx = Math.abs(e.changedTouches[0].clientX - ts.x);
    var dy = Math.abs(e.changedTouches[0].clientY - ts.y);
    if (dt < 300 && dx < 12 && dy < 12) {
      placed      = true;
      placedModel = modelTemplate.clone();
      placedModel.position.copy(reticle3d.position);
      placedModel.userData.bs = placedModel.scale.x;
      scene.add(placedModel);
      reticle3d.visible = false;
      reticleEl.style.display = 'none';
      status.textContent = 'Rotate phone to view all sides';
      showTip('Rotate to view all sides · Pinch to scale · Twist to rotate');
    }
  } else if (placedModel && e.touches.length === 0) {
    placedModel.userData.bs = placedModel.scale.x;
    pinchD = 0;
  }
}, {passive: false});

resetBtn.addEventListener('click', function() {
  if (placedModel) { scene.remove(placedModel); placedModel = null; }
  placed      = false;
  surfaceConf = 0;
  // Reset camera position to origin (keep orientation)
  camPos.set(0, CAMERA_HEIGHT, 0);
  updateCameraMatrix();
  reticle3d.visible = true;
  reticleEl.style.display = 'block';
  status.textContent = 'Point at floor — tap to place';
});

function showTip(m) {
  tip.textContent = m;
  tip.style.display = 'block';
  clearTimeout(tip._t);
  tip._t = setTimeout(function() { tip.style.display = 'none'; }, 3500);
}

// ── RENDER LOOP ───────────────────────────────────────────────────────
function resize() {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
}
resize();
window.addEventListener('resize', resize);

(function loop() {
  requestAnimationFrame(loop);
  if (camStarted) updateReticle();
  renderer.render(scene, camera);
})();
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
