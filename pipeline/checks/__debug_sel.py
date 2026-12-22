content = open('web/index.html', encoding='utf-8').read()

# Add state.sel property setter trace right after state initialization
old = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clust'
new = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clust'
# Find the state init and add __selTime and _sel backing field
old2 = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clusters:null,subjects:null,blurbs:null,books:null,loaded:false,term:"",sel:-1,hov:-1,connHoverRow:-1,connLoading:false,connError:null,connLinks:[],vibeActive:false,vibeResults:[],vibeHighlight:null,viewAnimating:false'
new2 = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clusters:null,subjects:null,blurbs:null,books:null,loaded:false,term:"",sel:-1,__selTime:null,_sel:-1,hov:-1,connHoverRow:-1,connLoading:false,connError:null,connLinks:[],vibeActive:false,vibeResults:[],vibeHighlight:null,viewAnimating:false'

count = content.count(old2)
if count == 1:
    content = content.replace(old2, new2)
    print('1. State init modified')
else:
    print('1. State init: found', count, 'occurrences')

# Add property setter for sel after state initialization
# Find where state is fully defined and add Object.defineProperty
old3 = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clusters:null,subjects:null,blurbs:null,books:null,loaded:false,term:"",sel:-1,__selTime:null,_sel:-1,hov:-1,connHoverRow:-1,connLoading:false,connError:null,connLinks:[],vibeActive:false,vibeResults:[],vibeHighlight:null,viewAnimating:false};'
new3 = 'let state={coords:null,genreIds:null,coarseIds:null,fineIds:null,popularity:null,isChildrens:null,meta:null,regionNames:null,clusters:null,subjects:null,blurbs:null,books:null,loaded:false,term:"",sel:-1,__selTime:null,_sel:-1,hov:-1,connHoverRow:-1,connLoading:false,connError:null,connLinks:[],vibeActive:false,vibeResults:[],vibeHighlight:null,viewAnimating:false};\nObject.defineProperty(state, "sel", {\n    get: function() { return this._sel; },\n    set: function(v) {\n        console.error("R1_SEL: state.sel set to " + v + " (was " + this._sel + ")");\n        this._sel = v;\n    }\n});'

if old3 in content:
    content = content.replace(old3, new3)
    print('2. sel property setter added')
else:
    print('2. sel setter pattern not found')
    # Try to find state init
    idx = content.find('let state={')
    if idx >= 0:
        print('Found state at', idx)
        print(repr(content[idx:idx+200]))

open('web/index.html', 'w', encoding='utf-8').write(content)
print('Done')