## Summary

-

## Test plan

- [ ] `py -3 -m py_compile clipper.py runtime.py clipper_paths.py server.py host/host.py host/agent.py`
- [ ] `py -3 -m pytest -q -m "not live"`
- [ ] Health check at `http://127.0.0.1:8734/health`
- [ ] One short clip save (mp4)
- [ ] Add-on still talks to Clipper after a reload
