# Faces

Renders the 20 portraits and the opening image. No photos and no real people: each face is mixed from the public domain [MakeHuman](https://github.com/makehumancommunity/makehuman) model in `cast.py`.

```bash
pip install bpy numpy scipy pillow
git clone --depth 1 https://github.com/makehumancommunity/makehuman
mkdir -p out
W=480 HERO=1 python run.py 28 1 2 3   # samples, then which faces
python grade.py                       # film look, saved to frontend/assets
```

About a minute for each face on two CPU cores.
