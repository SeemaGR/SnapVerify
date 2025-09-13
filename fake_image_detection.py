import streamlit as st
import hashlib
import imagehash
from PIL import Image, ExifTags, ImageEnhance
import matplotlib.pyplot as plt
import pandas as pd
import os

# -------------------
# PAGE CONFIG
# -------------------
st.set_page_config(
    page_title="SnapVerify – gOGig Fraud Detection",
    page_icon="🚖",
    layout="wide"
)

# -------------------
# CUSTOM CSS
# -------------------
st.markdown("""
<style>
h1 {font-family: 'Trebuchet MS'; font-size:48px; background: linear-gradient(to right, #ff512f,#dd2476);
-webkit-background-clip:text; color:transparent; font-weight:bold; margin-bottom:30px;}
.card {background:#fff; padding:20px; border-radius:15px; box-shadow:0 6px 18px rgba(0,0,0,0.2);
margin-bottom:15px; font-size:18px; transition: transform 0.2s;}
.card:hover {transform: scale(1.02);}
.status-authentic {color:#4CAF50; font-weight:bold; font-size:20px;}
.status-edited {color:#FFC107; font-weight:bold; font-size:20px;}
.status-exact {color:#FF5722; font-weight:bold; font-size:20px;}
.section-header {font-size:26px; font-weight:bold; color:#333; margin-top:25px; margin-bottom:15px;}
.thumbnail {width:100px; height:100px; object-fit:cover; margin-right:10px; border-radius:10px;}
</style>
""", unsafe_allow_html=True)

# -------------------
# APP TITLE
# -------------------
st.title("🚖 SnapVerify – AI Fraud Detection")
st.write("Ensuring authentic project submissions and preventing ghost/fake claims.")

# -------------------
# GLOBAL STORAGE
# -------------------
if "hash_store" not in st.session_state:
    st.session_state.hash_store = {}
if "results" not in st.session_state:
    st.session_state.results = {"Authentic": 0, "Edited Duplicate": 0, "Exact Duplicate": 0}
if "history" not in st.session_state:
    st.session_state.history = []

# -------------------
# EXCEL STORAGE SETUP
# -------------------
EXCEL_FILE = "snapverify_hashes.xlsx"
if os.path.exists(EXCEL_FILE):
    df_hashes = pd.read_excel(EXCEL_FILE)
else:
    df_hashes = pd.DataFrame(columns=[
        "MD5","pHash","dHash","aHash","wHash","Status","Format","Size","Mode",
        "Verdict","Confidence","Camera","Timestamp"
    ])

# -------------------
# HELPER FUNCTIONS
# -------------------
def preprocess(img):
    """ Normalize brightness & resize """
    img = img.convert("L")
    enhancer = ImageEnhance.Contrast(img)
    img = enhancer.enhance(2.0)
    img = img.resize((256, 256))
    return img

def compute_hashes(img):
    """ Compute multiple hashes for robustness """
    processed = preprocess(img)
    return {
        "phash": imagehash.phash(processed),
        "dhash": imagehash.dhash(processed),
        "ahash": imagehash.average_hash(processed),
        "whash": imagehash.whash(processed)
    }

def is_duplicate(new_hashes, stored_hashes, threshold=15):
    """ Compare across multiple hash types """
    matches = 0
    for htype in new_hashes:
        if abs(new_hashes[htype] - stored_hashes[htype]) < threshold:
            matches += 1
    return matches >= 2  # at least 2 hash types must agree

def extract_metadata(img):
    """Extract EXIF metadata from image"""
    metadata = {}
    try:
        exif = img.getexif()
        for tag, value in exif.items():
            decoded = ExifTags.TAGS.get(tag, tag)
            metadata[decoded] = value
    except:
        pass
    return metadata

# -------------------
# SIDEBAR STATS
# -------------------
st.sidebar.header("Live Stats")
for key, val in st.session_state.results.items():
    st.sidebar.metric(key, val)

# -------------------
# IMAGE UPLOAD
# -------------------
st.markdown('<div class="section-header">📂 Upload Branding Verification Photos</div>', unsafe_allow_html=True)
uploaded_files = st.file_uploader("Upload one or multiple images", type=["png","jpg","jpeg"], accept_multiple_files=True)

if uploaded_files:
    for uploaded_file in uploaded_files:
        img = Image.open(uploaded_file).convert("RGB")

        # --- Standardize image ---
        img_resized = img.resize((256, 256)).convert("L")

        st.image(img, caption="Uploaded Image", use_container_width=True)

        # --- Compute hashes ---
        md5_hash = hashlib.md5(img_resized.tobytes()).hexdigest()
        hashes = compute_hashes(img)

        # --- Metadata ---
        metadata = extract_metadata(img)
        camera = metadata.get("Model", "Unknown")
        ts = metadata.get("DateTime", str(pd.Timestamp.now()))

        # --- Default verdict ---
        verdict = "Authentic ✅"
        suggestion = "Looks good! No similar images found."
        confidence = 95
        status_class = "status-authentic"
        duplicate_found = False

        # --- Compare with previous ---
        for stored_md5, info in st.session_state.hash_store.items():
            if md5_hash == stored_md5:
                verdict = "Duplicate Detected 🚨 (Exact File)"
                suggestion = "Do not submit the same image twice."
                status_class = "status-exact"
                st.session_state.results["Exact Duplicate"] += 1
                confidence = 5
                duplicate_found = True
                break
            elif is_duplicate(hashes, info["hashes"], threshold=15):
                verdict = "Edited Duplicate ⚠ (Highly Similar)"
                suggestion = "This looks very similar to a previously submitted image."
                status_class = "status-edited"
                st.session_state.results["Edited Duplicate"] += 1
                confidence = 40
                duplicate_found = True
                break

        # --- If new authentic image ---
        if not duplicate_found:
            st.session_state.hash_store[md5_hash] = {"hashes": hashes, "status": "authentic"}
            st.session_state.results["Authentic"] += 1

        # ✅ Always add to history
        st.session_state.history.append({
            "image": img,
            "verdict": verdict,
            "suggestion": suggestion,
            "status_class": status_class,
            "md5": md5_hash
        })

        # --- Verdict card ---
        st.markdown(f'<div class="card {status_class}">{verdict}<br>'
                    f'🔎 {suggestion}<br>📊 Confidence Score: {confidence}%</div>',
                    unsafe_allow_html=True)

        # --- Store in Excel ---
        metadata_flat = {
            "MD5": md5_hash,
            "pHash": str(hashes["phash"]),
            "dHash": str(hashes["dhash"]),
            "aHash": str(hashes["ahash"]),
            "wHash": str(hashes["whash"]),
            "Status": verdict.split()[0],
            "Format": img.format,
            "Size": str(img.size),
            "Mode": img.mode,
            "Verdict": verdict,
            "Confidence": confidence,
            "Camera": camera,
            "Timestamp": ts
        }
        df_hashes = pd.concat([df_hashes, pd.DataFrame([metadata_flat])], ignore_index=True)
        df_hashes.to_excel(EXCEL_FILE, index=False)

    st.download_button(
        "📥 Download Hash Records",
        data=open(EXCEL_FILE,"rb").read(),
        file_name="snapverify_hashes.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

# -------------------
# PIE + BAR CHART DASHBOARD
# -------------------
st.markdown('<div class="section-header">📊 Real-Time Verification Dashboard</div>', unsafe_allow_html=True)
labels = list(st.session_state.results.keys())
sizes = list(st.session_state.results.values())

if sum(sizes) > 0:
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))

    # PIE chart
    wedges, texts, autotexts = ax[0].pie(
        sizes, labels=None,
        autopct=lambda pct: f"{int(round(pct/100.*sum(sizes)))}",
        startangle=90,
        colors=["#4CAF50", "#FFC107", "#FF5722"],
        textprops={'fontsize': 11, 'weight': 'bold'},
        pctdistance=0.6
    )
    for i, a in enumerate(autotexts):
        a.set_text(f"{labels[i]}\n{sizes[i]}")
        a.set_color("white")
        a.set_fontsize(11)
        a.set_weight("bold")

    ax[0].axis("equal")
    ax[0].set_title("Submission Distribution", fontsize=14, fontweight='bold')

    # BAR chart
    bars = ax[1].bar(labels, sizes, color=["#4CAF50", "#FFC107", "#FF5722"])
    ax[1].set_title("Number of Submissions", fontsize=14, fontweight='bold')
    ax[1].set_ylabel("Count", fontsize=12, fontweight='bold')
    ax[1].set_xticks(range(len(labels)))
    ax[1].set_xticklabels(labels, fontsize=12, rotation=0)

    for bar in bars:
        height = bar.get_height()
        ax[1].text(bar.get_x() + bar.get_width()/2, height + 0.05,
                   str(int(height)), ha='center', va='bottom',
                   fontweight='bold', fontsize=12)

    st.pyplot(fig)
else:
    st.info("No images analyzed yet. Upload project images to see verification stats.")

# -------------------
# HISTORY GALLERY
# -------------------
st.markdown('<div class="section-header">🖼 Submission History</div>', unsafe_allow_html=True)
if st.session_state.history:
    cols = st.columns(4)
    for i, h in enumerate(st.session_state.history[::-1]):
        with cols[i % 4]:
            st.image(h["image"], use_container_width=True)
            st.markdown(
                f"<div class='card {h['status_class']}'>"
                f"{h['verdict']}<br>"
                f"<span style='font-size:14px; color:#555;'>{h['suggestion']}</span>"
                f"</div>",
                unsafe_allow_html=True
            )
else:
    st.info("No history yet.")