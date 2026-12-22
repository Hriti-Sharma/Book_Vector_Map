content = open('web/index.html', encoding='utf-8').read()

# Add debug to renderPanel
old = 'function renderPanel(state){\n\n    const t0 = performance.now();\n\n    const side = document.getElementById("sideContent");\n\n    side.innerHTML = "";\n\n    try{\n\n        if(state.vibeActive && state.vibeResults.length){\n\n            renderVibePanel(side);\n\n        } else if(state.term){\n\n            // A search is active: keep showing the search results instead of\n            // stomping them with the previously selected book\'s panel.\n            renderSearchResults(state);\n\n        } else if(state.sel >= 0){\n\n            renderBookPanel(state);\n\n        } else {\n\n            renderEmptyPanel(side);\n\n        }'

new = 'function renderPanel(state){\n    console.error("R1_DEBUG: renderPanel called term=" + state.term + " sel=" + state.sel);\n\n    const t0 = performance.now();\n\n    const side = document.getElementById("sideContent");\n\n    side.innerHTML = "";\n\n    try{\n\n        if(state.vibeActive && state.vibeResults.length){\n\n            renderVibePanel(side);\n\n        } else if(state.term){\n\n            // A search is active: keep showing the search results instead of\n            // stomping them with the previously selected book\'s panel.\n            renderSearchResults(state);\n\n        } else if(state.sel >= 0){\n\n            renderBookPanel(state);\n\n        } else {\n\n            renderEmptyPanel(side);\n\n        }'

if old in content:
    content = content.replace(old, new)
    open('web/index.html', 'w', encoding='utf-8').write(content)
    print('Replaced renderPanel')
else:
    print('Could not find renderPanel')
    idx = content.find('function renderPanel')
    if idx >= 0:
        print(repr(content[idx:idx+500]))