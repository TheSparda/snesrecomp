"""Remove the launcher from a scaffolded project's CMakeLists.txt."""
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
a = s.index("# Shared Dear ImGui pre-boot launcher")
b = s.index("# Netplay is not built into this target.")
s = s[:a] + s[b:]
assert "recomp_ui" not in s
open(p, "w", encoding="utf-8", newline="\n").write(s)
