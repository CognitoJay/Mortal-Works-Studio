extends "res://studio/session.gd"
## Preserve the existing window, session history, picker and job lifecycle.
var adaptor=""
var return_project=""
var clothing=""
var clothes_only=false
func dispatch(req):
    var native_root=root
    if req.get("mode","") in ["both","body","face","inspect"]:
        root=adaptor
        if req.mode=="body" and clothes_only:
            req["clothing_only"]=true
            req["garment_source"]=clothing
        elif req.mode=="both" and clothing:
            req["garment_source"]=clothing
    super.dispatch(req)
    root=native_root

func open_result(data):
    super.open_result(data)
    if data.get("result","") and data.get("mode","") in ["inspect","body","face","both"]:
        d.rig_menu.applied.call_deferred(data)
