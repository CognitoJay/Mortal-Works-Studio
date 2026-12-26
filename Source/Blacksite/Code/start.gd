extends CanvasLayer
var hud
var message="Celestial Nexus"
var fraction=0.02
var display
var sans
func _ready():
    layer=100
    hud=Control.new()
    add_child(hud)
    hud.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    display=load("res://studio/fonts/MortalArcDisplay-Regular.ttf")
    sans=load("res://studio/fonts/MortalArc-Regular.ttf")
    hud.draw.connect(paint)
func advance(k,name_text):
    fraction=k
    message=name_text
    hud.queue_redraw()
func paint():
    var c=hud.size*.5
    var text=Color("e4d5b6")
    hud.draw_rect(Rect2(Vector2.ZERO,hud.size),Color("050d19"))
    for r in [38,45,61]:
        hud.draw_arc(c+Vector2(0,-89),r,.016,TAU,108,Color("95724a"),1.,true)
    for j in 8:
        var d=Vector2.from_angle(PI*.125+j*TAU/8.)
        hud.draw_line(c+Vector2(0,-89)+d*29.,c+Vector2(0,-89)+d*67.,text,1.2,true)
        hud.draw_circle(c+Vector2(0,-89)+d*61.,2.6,Color("90deff"))
    hud.draw_string(display,c+Vector2(-364,20),"CELESTIAL NEXUS",HORIZONTAL_ALIGNMENT_CENTER,728.,36,text)
    hud.draw_line(c+Vector2(-166,58),c+Vector2(166,58),Color("223b52"),2.)
    hud.draw_line(c+Vector2(-166,58),c+Vector2(-166+332*fraction,58),Color("6ed8f5"),2.)
    hud.draw_string(sans,c+Vector2(-370,99),message,HORIZONTAL_ALIGNMENT_CENTER,740.,18,Color("99b7d4"))
