# OpenPnP patches

PlaceStation changes to OpenPnP as a `git format-patch` series, applied in order on Jorropo's `press-play-walk-away` branch at commit `e359ded4`.

```sh
git clone https://github.com/Jorropo/openpnp.git && cd openpnp
git checkout e359ded4
git am /path/to/Placestation/software/openpnp/patches/*.patch
```

See [`../README.md`](../README.md#what-the-patches-add) for what each patch does. GPLv3, like OpenPnP.
