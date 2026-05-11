import os
import sys

# Add project root to path
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(os.path.dirname(current_dir))
if project_root not in sys.path:
    sys.path.append(project_root)

import json
import numpy as np
from PIL import Image
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix
import joblib
import matplotlib.pyplot as plt
from scipy.stats import entropy
from src.ml.deep_stego import get_dataset, train_proposed, train_shallow
from sklearn.linear_model import LogisticRegression

def extract_features_from_image(path_or_file, bins=64):
    """
    Extract enhanced features:
    1. LSB Entropy (measure of randomness in the LSB plane)
    2. RGB Histograms (distribution of colors per channel)
    3. Basic Stats (Mean, Var)
    """
    if isinstance(path_or_file, Image.Image):
        img = path_or_file.convert("RGB")
    else:
        img = Image.open(path_or_file).convert("RGB")
    
    arr = np.array(img)

    # 1. LSB Analysis
    # Extract LSB of each channel
    lsb_plane = arr & 1
    
    # Calculate entropy of the LSB plane (stego messages look random -> higher entropy)
    # Flatten and calculate entropy of the value distribution
    values, counts = np.unique(lsb_plane, return_counts=True)
    lsb_entropy = entropy(counts, base=2) if len(counts) > 1 else 0
    
    # LSB Mean (Fraction of 1s)
    lsb_fraction = lsb_plane.mean()

    # 2. RGB Histograms
    # Calculate histogram for each channel separately
    features = [lsb_entropy, lsb_fraction]
    
    for i in range(3): # R, G, B
        channel = arr[:, :, i]
        hist, _ = np.histogram(channel, bins=bins, range=(0, 256), density=True)
        features.extend(hist)

    # 3. Basic Stats
    features.append(arr.mean())
    features.append(arr.var())
    
    return np.array(features, dtype=float)


def augment_and_extract(image_path):
    """Generate 6 variations of an image and extract features from each."""
    img = Image.open(image_path).convert("RGB")
    features_list = []
    
    # Variations: Original, Rotate 90, 180, 270, Flip LR, Flip TB
    variations = [
        img,
        img.rotate(90),
        img.rotate(180),
        img.rotate(270),
        img.transpose(Image.FLIP_LEFT_RIGHT),
        img.transpose(Image.FLIP_TOP_BOTTOM)
    ]
    
    for var_img in variations:
        features_list.append(extract_features_from_image(var_img))
        
    return features_list

def load_dataset():
    X = []
    y = []

    # load clean images with augmentation
    if os.path.exists(CLEAN_DIR):
        print(f"Loading cover images from {CLEAN_DIR}...")
        files = [f for f in os.listdir(CLEAN_DIR) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
        for fname in files:
            path = os.path.join(CLEAN_DIR, fname)
            # Augment: 1 image -> 6 features
            feats = augment_and_extract(path)
            X.extend(feats)
            y.extend([0] * len(feats))

    # load stego images with augmentation
    if os.path.exists(STEGO_DIR):
        print(f"Loading stego images from {STEGO_DIR}...")
        files = [f for f in os.listdir(STEGO_DIR) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
        for fname in files:
            path = os.path.join(STEGO_DIR, fname)
            # Augment: 1 image -> 6 features
            feats = augment_and_extract(path)
            X.extend(feats)
            y.extend([1] * len(feats))
    
    if not X:
        print("Warning: No data found in dataset directories.")
        return np.array([]), np.array([])
    
    print(f"Dataset loaded: {len(X)} samples (after augmentation)")
    X = np.vstack(X)
    y = np.array(y)
    return X, y


def train_and_evaluate(save_model=True):
    print("--- 1. Loading & Preparing Dataset ---")
    # Load data for Deep Learning (Patches)
    # We use the deep_stego generator which loads both synth and real
    # OPTIMIZATION: Reduced sample size for quicker demonstration/verification
    print("WARNING DEMO MODE: Using reduced dataset size for speed.")
    X_dl_train, X_dl_test, y_dl_train, y_dl_test = get_dataset(num_samples=200) 
    
    print(f"Deep Learning Data: Train={X_dl_train.shape}, Test={X_dl_test.shape}")

    # --- 2. Train Deep Learning Models ---
    print("\n--- 2. Training Deep Learning Models ---")
    
    # Model A: ProposedNet (Deep + SRM)
    # OPTIMIZATION: Reduced epochs to 1 for speed
    print("Training ProposedNet (SRM-CNN)...")
    _, probs_prop, _ = train_proposed(X_dl_train, y_dl_train, X_dl_test, epochs=1) 
    
    # Model B: ShallowNet (Standard CNN)
    print("Training ShallowNet (Alternative CNN)...")
    _, probs_shal, _ = train_shallow(X_dl_train, y_dl_train, X_dl_test, epochs=1)
    
    # --- 3. Train Machine Learning Model (Random Forest) ---
    print("\n--- 3. Training Random Forest (Handcrafted Features) ---")
    # Note: RF needs feature extraction, not raw pixels
    # For simplicity in this demo script, we will re-load dataset as files for RF
    # OR we can assume X_dl contains patches we can extract features from?
    # X_dl is (N, 1, 64, 64). We can convert to PIL and extract.
    
    print("Extracting Handcrafted Features from Patches...")
    X_rf_train = []
    for i in range(len(X_dl_train)):
        # Convert (1, 64, 64) -> PIL
        arr = (X_dl_train[i, 0] * 255).astype(np.uint8)
        img = Image.fromarray(arr)
        X_rf_train.append(extract_features_from_image(img))
        
    X_rf_test = []
    for i in range(len(X_dl_test)):
        arr = (X_dl_test[i, 0] * 255).astype(np.uint8)
        img = Image.fromarray(arr)
        X_rf_test.append(extract_features_from_image(img))
        
    X_rf_train = np.array(X_rf_train)
    X_rf_test = np.array(X_rf_test)
    y_rf_train, y_rf_test = y_dl_train, y_dl_test # Same labels

    print("Training RandomForestClassifier...")
    clf = RandomForestClassifier(n_estimators=100, random_state=42)
    clf.fit(X_rf_train, y_rf_train)
    
    # Get RF Probabilities on Test Set
    probs_rf = clf.predict_proba(X_rf_test)[:, 1]

    # --- 4. Train Meta-Classifier (Stacking) ---
    print("\n--- 4. Training Ensemble Meta-Classifier ---")
    # Stack features: [Prob_Proposed, Prob_Shallow, Prob_RF]
    X_meta = np.column_stack((probs_prop, probs_shal, probs_rf))
    y_meta = y_dl_test
    
    meta_clf = LogisticRegression()
    meta_clf.fit(X_meta, y_meta)
    
    # Evaluate Meta-Classifier
    y_pred_meta = meta_clf.predict(X_meta)
    
    acc = accuracy_score(y_meta, y_pred_meta)
    prec = precision_score(y_meta, y_pred_meta, zero_division=0)
    rec = recall_score(y_meta, y_pred_meta, zero_division=0)
    f1 = f1_score(y_meta, y_pred_meta, zero_division=0)

    print(f"\n[OK] ENSEMBLE RESULTS:")
    print(f"Accuracy: {acc:.3f}, Precision: {prec:.3f}, Recall: {rec:.3f}, F1: {f1:.3f}")
    
    # Coefficients showing model importance
    print(f"Meta-Weights: Proposed={meta_clf.coef_[0][0]:.2f}, Shallow={meta_clf.coef_[0][1]:.2f}, RF={meta_clf.coef_[0][2]:.2f}")

    metrics = {
        "accuracy": float(acc),
        "precision": float(prec),
        "recall": float(rec),
        "f1": float(f1),
        "weights": {
            "ProposedNet": float(meta_clf.coef_[0][0]),
            "ShallowNet": float(meta_clf.coef_[0][1]),
            "RandomForest": float(meta_clf.coef_[0][2])
        }
    }

    if save_model:
        joblib.dump(clf, os.path.join(MODELS_DIR, "rf_model.joblib"))
        
        # Actually RF doesn't strictly need scaler, but the file expects it.
        # Let's fit a scaler on RF features just to save it validly.
        scaler = StandardScaler()
        scaler.fit(X_rf_train)
        joblib.dump(scaler, os.path.join(MODELS_DIR, "scaler.joblib"))
        
        joblib.dump(meta_clf, os.path.join(MODELS_DIR, "meta_model.joblib"))
    
    # Save metrics JSON
    with open(os.path.join(ANALYSIS_DIR, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)

    return clf, scaler, metrics

# Paths relative to this file (src/ml/train.py) -> project root is ../../
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODELS_DIR = os.path.join(BASE_DIR, "models")
ANALYSIS_DIR = os.path.join(BASE_DIR, "static", "analysis")

# Define Dataset Paths
DATASET_DIR = os.path.join(BASE_DIR, "NewDataset")
CLEAN_DIR = os.path.join(DATASET_DIR, "cover")
STEGO_DIR = os.path.join(DATASET_DIR, "stego")

os.makedirs(MODELS_DIR, exist_ok=True)
os.makedirs(ANALYSIS_DIR, exist_ok=True)

def predict_image_proba(image_path_or_file):
    # load model and scaler
    model_path = os.path.join(MODELS_DIR, "rf_model.joblib")
    scaler_path = os.path.join(MODELS_DIR, "scaler.joblib")
    if not os.path.exists(model_path) or not os.path.exists(scaler_path):
        # Fallback if no model exists (for demo purposes)
        if os.environ.get("FLASK_ENV") == "development":
            return 0.5
        raise FileNotFoundError("Model not found. Run train_model.py to train and save model first.")

    clf = joblib.load(model_path)
    scaler = joblib.load(scaler_path)

    features = extract_features_from_image(image_path_or_file)
    X = scaler.transform([features])
    proba = clf.predict_proba(X)[:, 1][0]
    return proba


if __name__ == "__main__":
    train_and_evaluate()
