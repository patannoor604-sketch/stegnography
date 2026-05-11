import os
import cv2
import numpy as np
import joblib
from sklearn.svm import SVC

# Paths to datasets
normal_path = r"dataset/clean_images"
stego_path = r"dataset/stego_images"

# Feature extraction
def extract(img_path):
    img = cv2.imread(img_path, 0)
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {img_path}")
    return [np.mean(img), np.std(img), np.var(img)]

# Prepare training data
X, y = [], []

for label, folder in enumerate([normal_path, stego_path]):
    for file in os.listdir(folder):
        file_path = os.path.join(folder, file)
        X.append(extract(file_path))
        y.append(label)

# Train SVM with probability enabled
model = SVC(probability=True)
model.fit(X, y)

# Save model
joblib.dump(model, "stego_model.pkl")
print("✅ Model trained and saved as 'stego_model.pkl'")
