extends "../Code/start.gd"
var forge
func _ready():
    super._ready()
    var dir=OS.get_environment("MW_NEXUS").replace("\\","/").trim_suffix("/")
    var fonts=load(dir+"/Interface/lettering.gd").new()
    if not fonts.open(dir):return
    display=fonts.face
    sans=fonts.face
    var image=Image.load_from_file(dir+"/Interface/Brand/Mortal-Works.png")
    var hardware=Image.load_from_file(dir+"/Interface/Concepts/Blacksite.png")
    if image and hardware and not image.is_empty() and not hardware.is_empty():
        image.generate_mipmaps()
        forge=load(dir+"/Interface/ironwork.gd").new()
        forge.bind(hud,ImageTexture.create_from_image(hardware),ImageTexture.create_from_image(image),display)

func paint():
    if not forge:
        super.paint()
        return
    var c=(hud.size*.5).round()
    hud.draw_rect(Rect2(Vector2.ZERO,hud.size),Color("0b0b0d"))
    var radius=clampf(hud.size.y*.213,81.,213.)
    var axis=c-Vector2(0.,radius*.4)
    var box=Vector2(radius*1.57,radius*1.85)
    forge.badge(Rect2(axis-box*.5,box))
    var centre=axis.y+radius+64.
    hud.draw_string(display,Vector2(c.x-372.,centre),"MORTAL WORKS" if OS.get_environment("NX_ENTRY")=="director" else "CELESTIAL NEXUS",HORIZONTAL_ALIGNMENT_CENTER,744.,40,forge.PAPER)
    forge.rail(c.x-182.,centre+36.,364.,fraction,false)
    hud.draw_string(sans,Vector2(c.x-384.,centre+80.),message,HORIZONTAL_ALIGNMENT_CENTER,768.,20,forge.FIRE)
