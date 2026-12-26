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

`scene.py` renders the arrest: posed bodies in the corridor, at the door, and outside. It needs the `rigs` folder of the same model.

```bash
mkdir -p arrest && python scene.py 1440 28 corridor door walk   # width, samples, which shots
```

The last shot is made once for each person, with their own head: `python scene.py 1280 18 1 2`, then `CROP=.26,.74,0,1 python scene.py 1280 18 3 4 5 …`, then `python arrest_grade.py arrest/`. It takes about a minute and a quarter each.

`face2.py` is a newer `face.py` with a lower hairline, finer beards and eyebrows, a hat, and film noir light. Only number 4 uses it so far, for both his portrait and his arrest shot. To use it for someone else, import from `face2` instead of `face` in `run.py` and `scene.py`.
