extends RefCounted
# Match Engine/performance.py for sliders. Sequence keys already contain the mix.
const SPEECH=["MBP","AH","AE","EH","EE","IH","OH","OO","UH","FV","TH","L","CH","S","KG","R","TDN","Breath"]
const EXAMPLES=["Map / bee / pie","Father","Cat","Bed","See","Sit","Go","Food","Book","Five / vine","Think / this","Leaf","Chair / shoe","Sun / zoo","Key / go","Red","Tea / day / no","Inhale"]
const ACTING=["Neutral","Smile","Laugh","Blink","Wink","Surprise","Concern","Anger","Disgust","Puff","Open"]
const GAZE=["Left","Right","Up","Down"]
const GROUPS=["All channels","Lids & gaze","Brow & cheek","Jaw","Mouth","Tongue","Display"]
static func conflict(v,a,b):
	var amount=v.get(a,0.)-v.get(b,0.)
	if a in v:v[a]=maxf(0.,amount)
	if b in v:v[b]=maxf(0.,-amount)

static func limit(v,names,total):
	var mass=0.
	for n in names:mass+=v.get(n,0.)
	if mass>total:
		for n in names:
			if n in v:v[n]*=total/mass

static func reduce(v,key,amount):
	if key in v:v[key]*=maxf(0.,1.-amount)

static func mix(values:Dictionary) -> Dictionary:
	var v=values.duplicate()
	for side in ["Left","Right"]:
		conflict(v,"eyeLookIn"+side,"eyeLookOut"+side)
		conflict(v,"eyeLookUp"+side,"eyeLookDown"+side)
		conflict(v,"mouthSmile"+side,"mouthFrown"+side)
		var blink=v.get("eyeBlink"+side,0.)
		for key in ["eyeWide","eyeSquint","eyeLookIn","eyeLookOut","eyeLookUp","eyeLookDown"]:
			reduce(v,key+side,blink)
		limit(v,["eyeSquint"+side,"cheekSquint"+side],1.28)
		limit(v,["mouthSmile"+side,"mouthDimple"+side,"mouthStretch"+side,"mouthFrown"+side],1.37)
		limit(v,["noseSneer"+side,"mouthUpperUp"+side],1.34)
	var extras={}
	for name in v:
		if name.begins_with("eye") and name.contains("Aux"):extras[name.substr(name.find("Aux"))]=true
	for aux in extras:
		var closed=maxf(v.get("eyeBlinkLeft",0.),v.get("eyeBlinkRight",0.))
		reduce(v,"eyeBlink"+aux,closed)
		closed+=v.get("eyeBlink"+aux,0.)
		for axes in [["eyeLookIn","eyeLookOut"],["eyeLookUp","eyeLookDown"]]:
			conflict(v,axes[0]+aux,axes[1]+aux)
			var dose=0.
			for suffix in ["Left","Right"]:
				dose=maxf(dose,v.get(axes[0]+suffix,0.)+v.get(axes[1]+suffix,0.))
			for key in axes:reduce(v,key+aux,maxf(closed,dose))
	for key in ["jaw","mouth"]:conflict(v,key+"Left",key+"Right")
	for key in ["jawOpen","mouthUpperUpLeft","mouthUpperUpRight","mouthLowerDownLeft","mouthLowerDownRight",
		"tongueOut","tongueTipUp","lipsRound","lipsWhistle","lipBite"]:
		reduce(v,key,v.get("mouthClose",0.))
	limit(v,["mouthPucker","mouthFunnel"],1.24)
	limit(v,["lipsRound","lipsWhistle"],1.)
	limit(v,["tongueOut","tongueBack"],1.)
	var signals=v.keys().filter(func(k):return k.begins_with("voice_"))
	limit(v,signals,1.)
	var rounding=v.get("lipsRound",0.)+v.get("lipsWhistle",0.)
	if rounding:
		for k in ["mouthFunnel","mouthPucker","lipBite","mouthStretchLeft","mouthStretchRight","tongueOut"]:
			reduce(v,k,rounding)
	if "jawOpen" in v or rounding or v.get("tongueOut",0.) or v.get("lipBite",0.):
		v["jawOpen"]=max(v.get("jawOpen",0.),.81*v.get("lipsRound",0.)+.51*v.get("lipsWhistle",0.),.64*v.get("tongueOut",0.),.19*v.get("lipBite",0.))
	if "mouthRest" in v:limit(v,["jawOpen","mouthClose","mouthRest"],1.)
	return v

static func sample(keys:Array, t:float) -> Dictionary:
	if not keys:return {}
	var lo=0
	var hi=keys.size()-1
	if t<=keys[0][0]:return keys[0][1]
	if t>=keys[hi][0]:return keys[hi][1]
	while hi-lo>1:
		var k=(lo+hi)>>1
		if keys[k][0]<=t:lo=k
		else:hi=k
	var a=keys[lo][1]
	var b=keys[hi][1]
	var u=(t-keys[lo][0])/(keys[hi][0]-keys[lo][0])
	var result={}
	for key in a:result[key]=a[key]*(1.-u)
	for key in b:result[key]=result.get(key,0.)+b[key]*u
	return result

static func group(name:String) -> int:
	if name.begins_with("eye"):return 1
	if name.begins_with("jaw"):return 3
	if name.begins_with("mouth") or name.begins_with("lip"):return 4
	if name.begins_with("tongue"):return 5
	if name.begins_with("voice_"):return 6
	return 2

static func human_name(key:String) -> String:
	if key.begins_with("voice_"):return "Display   "+key.substr(6)
	return key.capitalize().replace(" Left","   L").replace(" Right","   R")



static func compact(raw:Dictionary)->Dictionary:
	var w=raw.duplicate()
	var sum=0.
	for k in ["JawAh","JawLower","EE","OO"]:sum+=w.get(k,0.)
	var dose=(1.-w.get("MBP",0.))/maxf(1.,sum)
	for k in ["JawAh","JawLower","EE","OO"]:
		if k in w:w[k]*=dose
	conflict(w,"GazeL","GazeR")
	return w

static func expand(raw:Dictionary,info:Dictionary,labels:Array)->Dictionary:
	var result={}
	for key in labels:result[key]=0.
	var v=compact(raw)
	for name in v:
		if name not in info.recipes:
			if name in result:result[name]=minf(1.,result[name]+v[name])
			continue
		for key in info.recipes[name]:
			if key in result:result[key]=minf(1.,result[key]+v[name]*info.recipes[name][key])
	return result
