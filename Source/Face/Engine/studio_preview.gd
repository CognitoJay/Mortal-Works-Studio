extends SceneTree
# The shared Studio installation and its standard launcher stay untouched.
func _initialize():open_review.call_deferred()

func open_review():
	var here=get_script().resource_path.get_base_dir()
	var adapter=load(here.get_base_dir().path_join("Desk/studio_playback.gd"))
	if adapter==null:quit(2);return
	var player=adapter.new()
	root.add_child(player)
	var ready=await player.boot()
	if not ready:quit(2)
