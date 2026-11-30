# OpenPnP patches

PlaceStation changes to OpenPnP as a `git format-patch` series. They apply in order on **official OpenPnP, branch `test`, commit `ddb568e8`** (20 Nov 2026).

That branch already contains Jorropo's Press Play Walk Away (closed-loop pick offset correction) and Derek Konigsberg's nozzle-reach planner filter, so no third-party fork is needed any more.

```sh
git clone --branch test https://github.com/openpnp/openpnp.git && cd openpnp
git checkout ddb568e8
git am /path/to/Placestation/software/openpnp/patches/*.patch
mvn package -DskipTests
```

Tested: full source compiles, and 96 unit tests pass (JobProcessorTest including the nozzle-reach cases, BasicJobTest, ReferenceJobProcessorRetryTests, GcodeDriverTest, PhotonFeederTest including Feed After Pick).

See [`../README.md`](../README.md#what-the-patches-add) for what each patch does. GPLv3, like OpenPnP.
