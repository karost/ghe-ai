p = "lab/recover.py"
s = open(p).read()
old1 = 'return None if r.returncode == 0 else r.stderr[-500:]'
new1 = 'return None if r.returncode == 0 else f"Test:\\n{test}\\n{r.stderr[-500:]}"'
old2 = 'return re.sub(r"```(?:python)?", "", reply).strip()'
new2 = ('block = re.search(r"```(?:python)?\\s*\\n(.*?)```", reply, re.S)\n'
        '    return (block.group(1) if block else reply).strip()')
assert old1 in s and old2 in s, "already fixed, or file differs"
open(p, "w").write(s.replace(old1, new1).replace(old2, new2))
print("fixed", p)
