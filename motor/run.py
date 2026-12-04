import sys, engine, guiones
k=sys.argv[1]; spec=guiones.ALL[k]
if len(sys.argv)>2: spec["_test"]=[float(x) for x in sys.argv[2:]]
print(engine.render(spec, f"/home/claude/tv/out_{k}"))
