import ast, sys, json, glob
ids=[]
for path in sorted(glob.glob(sys.argv[1]+"/*.py")):
    tree=ast.parse(open(path,encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="_" and node.args and isinstance(node.args[0],ast.Constant) and isinstance(node.args[0].value,str):
            s=node.args[0].value
            if s not in ids: ids.append(s)
json.dump(ids,open(sys.argv[2],"w",encoding="utf-8"),ensure_ascii=False,indent=0)
print(len(ids))
