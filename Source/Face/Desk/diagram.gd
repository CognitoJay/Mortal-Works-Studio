extends Control
const P = preload("res://paint.gd")
const Chart = preload("res://chart.gd")
var mini:=false
var marks:={}
var segments=[]
func _ready():
	mouse_filter=Control.MOUSE_FILTER_IGNORE
	if mini:return
	for i in range(0,Chart.TRI.size(),3):
		for j in 3:
			var a=Chart.TRI[i+j]
			var b=Chart.TRI[i+(j+1)%3]
			var line=Vector2i(mini(a,b),maxi(a,b))
			if not marks.has(line):
				marks[line]=true
				segments.append(line)

func stroke(v:Array,c:Color,w:float):
	var line=PackedVector2Array()
	for i in range(0,v.size(),2):
		line.append(Vector2(v[i],v[i+1])*size.x/40.0)
	draw_polyline(line,c,w,true)

func _draw():
	if mini:
		stroke([20,2,35,10,33,27,20,38,7,27,5,10,20,2],P.MINT,1.7)
		stroke([5,10,14,14,20,25,26,14,35,10],P.MINT,1.75)
		stroke([7,27,13,21,20,30,27,21,33,27],P.MINT,1.3)
		stroke([20,2,20,13],P.MINT,1.6)
		draw_circle(Vector2(.5,.375)*size.x,2,P.GOLD,true,-1,true)
		return
	var center=size*Vector2(.49,.465)
	var radius=minf(size.x*.47,size.y*.47)
	if radius<1:return
	var b=Basis(Vector3.UP,.31)*Basis(Vector3.RIGHT,-.063)
	var xy=PackedVector2Array()
	var colors=[]
	for i in 6:
		var r=radius*(.68+float(i)*.065)
		draw_arc(center,r,0,TAU,160,Color(P.MINT,.16 if i in [0,5] else .038),1,true)
	for i in 100:
		var d=Vector2.from_angle(TAU*i/100.)
		draw_line(center+d*(radius*.991),center+d*radius*(1.023 if i%5==0 else 1.001),Color(P.DIM,.4 if i%5==0 else .2),1.,true)
	for pt in Chart.POINTS:
		var q=b*(pt-Vector3(0,0,1))
		var k=radius*.102*(1.+q.z*.011)
		xy.append(center+Vector2(q.x,-q.y+.6)*k)
		colors.append(clampf((q.z+5.)/11.,0.,1.))
	for edge in segments:
		var a=xy[edge.x]
		var z=xy[edge.y]
		var f=colors[edge.x]
		var v=Chart.POINTS[edge.x]
		var feature=abs(v.y+3.7)<1.1 and abs(v.x)<2.75 or abs(v.y-2.)<1.15 and abs(abs(v.x)-3.)<2.
		var light=P.MINT.lerp(Color("bed6e1"),clampf(v.x/6.,.0,1.))
		draw_line(a,z,Color(light,(.074+f*f*.36)*(1.36 if feature else .89)),1.0,true)
	for i in range(0,xy.size(),2):
		draw_circle(xy[i],1.35,Color(P.MINT,colors[i]*.56),true,-1,true)
	for i in [10,33,263,1,61,291,152,70,300,234,454]:
		draw_circle(xy[i],6.5,Color(P.GOLD,.4),false,1.,true)
		draw_circle(xy[i],2.9,P.GOLD,true,-1,true)
	for d in [Vector2(1,1),Vector2(-1,1),Vector2(-1,-1),Vector2(1,-1)]:
		var origin=center+d*radius*.92
		draw_line(origin,origin-Vector2(d.x*20.,0),P.MUTED,1.3)
		draw_line(origin,origin-Vector2(0,d.y*20.),P.MUTED,1.3)
