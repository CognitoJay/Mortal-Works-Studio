extends RefCounted
## Optional drawing hooks from the installed Blacksite extension.
## Keep its local fonts, graphics and scripts in place. Never load a project
## path or an unverified script as part of a linked Studio review.
const COMPONENTS={
	"backdrop.gdshaderinc": "6d2d8859b1bbac6b4dc17afe2fdc9a37ae1b0b6d8de0a3f5a8e8bb44dd2f7b7c",
	"Brand/Mortal-Works.png": "f015b3d4ded6d180992874fbb494a17c0861a26d53c214b8ac7e68073ec0449d",
	"Concepts/Blacksite.png": "5b61c7cf5327ad5785c567180ad4ce8053a63a1c38598e4c337f210639c3403d",
	"console.gd": "3fd8a77b23e9fe89b7eded8efbae2b8a4f0932422307c75711a06e0d3a8686c6",
	"ironwork.gd": "f4493d4ee76ba9897928ecb6cef82b9889b381e874d4a3816d06fd64772f02d1",
	"lettering.gd": "ac7381b31bfc94b286781813391338165a5f3999b8db449797782a08e8d9c529",
	"studio_ink.gd": "588e9b3e70050c46a6132f6c758a9d157ecb5681f688299c7b3cc5fe315b9f3c",
	"studio_theme.gd": "7f523781bc0726184b95ec0fb78eee6546af7c49f0c784e9fa18b235a853f62c",
	"studio_tints.gdshader": "357a0d7f69fc6017f23fb39d611cfdb474a453d930f79e788d68f7871e4ab0be",
	"Type/MWSector-Bold.ttf": "7e8da606b19572f8f0fb809bc1c647a8a240c2c042249fcc58d26c1411241a2f",
	"Type/MWSector-Medium.ttf": "49c97f028313b3920eab500ee473b5a264954fb6c00bfaddaacc43d63873cf37"
}

static func available(studio_root:String)->String:
	var path=studio_root.replace("\\","/").simplify_path().get_base_dir().path_join("Mortal-Works-Nexus")
	if not path.is_absolute_path() or path.begins_with("//"):return ""
	var folder=path.path_join("Interface")
	var manifest=path.path_join("Checksums.sha256")
	if FileAccess.file_exists(manifest) and FileAccess.get_sha256(manifest)=="6eefd0f3459488b1f17f5edea5431c43e70a543d211a27888dee3a4b819f54db":
		var verified=0
		for row in FileAccess.get_file_as_string(manifest).split("\n",false):
			var rel=row.substr(66).strip_edges()
			if not rel.begins_with("Interface/"):continue
			var local=path.path_join(rel)
			if not FileAccess.file_exists(local) or FileAccess.get_sha256(local)!=row.left(64):return ""
			verified+=1
		if verified>=20:return path
		return ""
	for key in COMPONENTS:
		var p=folder.path_join(key)
		if not FileAccess.file_exists(p) or FileAccess.get_sha256(p)!=COMPONENTS[key]:return ""
	return path

static func texture(path:String,mips:bool):
	var img=Image.load_from_file(path)
	if not img or img.is_empty():return
	if mips:img.generate_mipmaps()
	return ImageTexture.create_from_image(img)

static func attach(studio_root:String,main):
	var base=available(studio_root)
	if base.is_empty():return
	var folder=base.path_join("Interface")
	var typeface=load(folder.path_join("lettering.gd"))
	var hooks=load(folder.path_join("studio_theme.gd"))
	if not typeface or not hooks or not typeface.can_instantiate() or not hooks.can_instantiate():return
	var kit=typeface.new()
	if not kit.open(base):return
	var logo=texture(folder.path_join("Brand/Mortal-Works.png"),true)
	var iron=texture(folder.path_join("Concepts/Blacksite.png"),false)
	if not logo or not iron:return
	var renderer=hooks.new()
	var context={"home":base,"main":main,"hud":{"kit":kit,"iron":iron,"logo":logo}}
	if renderer.attach(context) and renderer.hooked==9:return renderer
