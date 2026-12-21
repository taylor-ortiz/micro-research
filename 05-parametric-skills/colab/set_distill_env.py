import os

os.environ["ONLY_DISTILL"] = "1"
os.environ["EPOCHS"] = "3"
print("Configured ONLY_DISTILL=1, EPOCHS=3")
