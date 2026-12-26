extends GLTFDocumentExtension
# glTF COLOR_0 is linear. In the Compatibility renderer StandardMaterial3D
# multiplies these raw values into the sRGB albedo. Convert the color stream
# before ImporterMesh quantizes dark gradients. Never touch the file or any
# shared buffer view in the GLB (skinning, positions, normals, or animation).

func _import_preflight(state:GLTFState,_extensions:PackedStringArray)->Error:
	if RenderingServer.get_current_rendering_method()!="gl_compatibility":return OK
	var doc=state.json
	var data=state.glb_data
	if data.is_empty() or not doc.has("accessors") or not doc.has("bufferViews"):return OK
	var mapped={}
	for mesh in doc.get("meshes",[]):
		for surface in mesh.get("primitives",[]):
			var attr=surface.get("attributes",{})
			if not attr.has("COLOR_0"):continue
			var key=int(attr.COLOR_0)
			if key<0 or key>=doc.accessors.size():continue
			if key not in mapped:
				var encoded=encode(doc,doc.accessors[key],data)
				if encoded.is_empty():continue
				while data.size()%4:data.append(0)
				var view=doc.bufferViews.size()
				doc.bufferViews.append({"buffer":0,"byteOffset":data.size(),"byteLength":encoded.size(),"target":34962})
				data.append_array(encoded)
				mapped[key]=doc.accessors.size()
				doc.accessors.append({"bufferView":view,"count":encoded.size()/4,"type":"VEC4","componentType":5121,"normalized":true})
			attr.COLOR_0=mapped[key]
	if not mapped.is_empty():
		doc.buffers[0].byteLength=data.size()
		state.glb_data=data
		state.json=doc
	return OK

func encode(doc:Dictionary,accessor:Dictionary,source:PackedByteArray) -> PackedByteArray:
	var count=int(accessor.get("count",0))
	var width={"VEC3":3,"VEC4":4}.get(accessor.get("type"),0)
	var step={5126:4,5123:2,5121:1}.get(int(accessor.get("componentType",0)),0)
	var output=PackedByteArray()
	if count<=0 or count>16000000 or not width or not step:return output
	output.resize(count*4)
	if width==3 and not accessor.has("bufferView"):
		for row in count:output[row*4+3]=255
	if accessor.has("bufferView") and not convert_rows(doc,source,accessor,step,width,count,{},output):
		return PackedByteArray()
	if accessor.has("sparse"):
		var sp=accessor.sparse
		if not convert_rows(doc,source,sp.values,step,width,int(sp.count),sp.indices,output):return PackedByteArray()
	return output

func convert_rows(doc:Dictionary,source:PackedByteArray,section:Dictionary,step:int,width:int,count:int,ids:Dictionary,output:PackedByteArray) -> bool:
	var vi=int(section.get("bufferView",-1))
	if vi<0 or vi>=doc.bufferViews.size():return false
	var view=doc.bufferViews[vi]
	var base=int(view.get("byteOffset",0))+int(section.get("byteOffset",0))
	var stride=int(view.get("byteStride",width*step))
	if base<0 or stride<width*step or base+(count-1)*stride+width*step>source.size():return false
	var index_base=0
	var index_step=0
	if not ids.is_empty():
		var i=int(ids.get("bufferView",-1))
		if i<0 or i>=doc.bufferViews.size():return false
		index_base=int(doc.bufferViews[i].get("byteOffset",0))+int(ids.get("byteOffset",0))
		index_step={5121:1,5123:2,5125:4}.get(int(ids.componentType),0)
		if not index_step or index_base<0 or index_base+count*index_step>source.size():return false
	var bounds=output.size()
	for row in count:
		var offset=base+row*stride
		var target=row*4
		if index_step:
			var idx=index_base+row*index_step
			target=4*(source[idx] if index_step==1 else (source.decode_u16(idx) if index_step==2 else source.decode_u32(idx)))
			if target<0 or target+3>=bounds:return false
		var c:Color
		if step==4:
			c=Color(source.decode_float(offset),source.decode_float(offset+4),source.decode_float(offset+8),source.decode_float(offset+12) if width==4 else 1.)
		elif step==2:
			c=Color(source.decode_u16(offset)/65535.,source.decode_u16(offset+2)/65535.,source.decode_u16(offset+4)/65535.,source.decode_u16(offset+6)/65535. if width==4 else 1.)
		else:
			c=Color.from_rgba8(source[offset],source[offset+1],source[offset+2],source[offset+3] if width==4 else 255)
		output.encode_u32(target,c.linear_to_srgb().to_abgr32())
	return true
