content = open('web/index.html', encoding='utf-8').read()

old_state = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clusterLabels:null,books:null,manifest:null,bookCount:null,width:0,height:0,dpr:1,sel:-1,hov:-1,hidden:new Set(),childrensHidden:false,selectedGenres:new Set(),term:"",loaded:false,vibeActive:false,vibeResults:[],vibeHighlight:new Set(),visibleMask:null,visibleCount:0,x0:0,x1:0,y0:0,y1:0,connLinks:[],connLoading:false,connError:null,connAnim:null,connHoverRow:-1,__hoverGenre:-1,__panGesture:false,__wheelGesture:false,__zoomGesture:false}'
new_state = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clusterLabels:null,books:null,manifest:null,bookCount:null,width:0,height:0,dpr:1,sel:-1,__selTime:null,_sel:-1,hov:-1,hidden:new Set(),childrensHidden:false,selectedGenres:new Set(),term:"",loaded:false,vibeActive:false,vibeResults:[],vibeHighlight:new Set(),visibleMask:null,visibleCount:0,x0:0,x1:0,y0:0,y1:0,connLinks:[],connLoading:false,connError:null,connAnim:null,connHoverRow:-1,__hoverGenre:-1,__panGesture:false,__wheelGesture:false,__zoomGesture:false}'

count = content.count(old_state)
if count == 1:
    content = content.replace(old_state, new_state)
    print('1. State init modified')
else:
    print('1. State init: found', count, 'occurrences')

old_end = 'term:"",loaded:false,vibeActive:false,vibeResults:[],vibeHighlight:new Set(),visibleMask:null,visibleCount:0,x0:0,x1:0,y0:0,y1:0,connLinks:[],connLoading:false,connError:null,connAnim:null,connHoverRow:-1,__hoverGenre:-1,__panGesture:false,__wheelGesture:false,__zoomGesture:false}'
new_end = 'term:"",loaded:false,vibeActive:false,vibeResults:[],vibeHighlight:new Set(),visibleMask:null,visibleCount:0,x0:0,x1:0,y0:0,y1:0,connLinks:[],connLoading:false,connError:null,connAnim:null,connHoverRow:-1,__hoverGenre:-1,__panGesture:false,__wheelGesture:false,__zoomGesture:false};\nObject.defineProperty(state, "sel", {\n    get: function() { return this._sel; },\n    set: function(v) {\n        console.error("R1_SEL: state.sel set to " + v + " (was " + this._sel + ")");\n        this._sel = v;\n    }\n});'

count = content.count(old_end)
if count == 1:
    content = content.replace(old_end, new_end)
    print('2. sel property setter added')
else:
    print('2. sel setter end: found', count, 'occurrences')

open('web/index.html', 'w', encoding='utf-8').write(content)
print('Done')