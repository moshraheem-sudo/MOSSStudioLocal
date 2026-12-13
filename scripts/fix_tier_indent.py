path = 'app.py'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

bad = '''        else:

            if ram >= 32 and physical_cores >= 8:

                recommended = 3

            tier = "High-End CPU without GPU (CPU High-end)"

            elif ram >= 16 and physical_cores >= 4:

                recommended = 2

            tier = "Mid-Range CPU without GPU (CPU Mid-range)"

            else:

                recommended = 1

            tier = "Low-Spec PC / Basic CPU"'''

good = '''        else:
            if ram >= 32 and physical_cores >= 8:
                recommended = 3
                tier = "High-End CPU without GPU (CPU High-end)"
            elif ram >= 16 and physical_cores >= 4:
                recommended = 2
                tier = "Mid-Range CPU without GPU (CPU Mid-range)"
            else:
                recommended = 1
                tier = "Low-Spec PC / Basic CPU"'''

text = text.replace(bad, good)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print("SUCCESS: hardware tier indent fixed")

