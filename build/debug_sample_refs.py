import sys, os, re
sys.path.insert(0, r"D:\deepseek\docx-naturalizer\src")
os.environ["DN_MODEL_DIR"] = r"D:\deepseek\docx-naturalizer\build\dist\9rain-full"

from collections import Counter
from docx_naturalizer.core import pipeline, local_model
from docx_naturalizer.core.content import ContentConfig, rewrite_paragraph
from docx_naturalizer.core.postprocess import postprocess
from docx_naturalizer.core.shaping import shape
from docx_naturalizer.core.metrics import figrefs, citations
from docx_naturalizer.core.verify import snapshot

path = r"D:\xiazai\测试样本.docx"
opts = pipeline.Options(mode="clean", content=pipeline._content_for("standard") if hasattr(pipeline, "_content_for") else ContentConfig())
try:
    from docx_naturalizer.cli import _content_for
    opts = pipeline.Options(mode="clean", content=_content_for("standard"))
except Exception:
    pass

package = pipeline.DocxPackage.open(path)
views = pipeline._iter_body_views(package)
styles = pipeline.StyleMap(package)
pipeline.assign_kinds(views, styles)

model = local_model.load_default()
print("model loaded:", bool(model))
try:
    for view in views:
        if view.kind != pipeline.Kind.BODY.value or view.is_frozen:
            continue
        for block in view.blocks:
            old = block.text
            if not old.strip() or len(old.strip()) < 8:
                continue
            raw = model.rewrite(old)
            if not raw:
                continue
            cand = shape(postprocess(raw, old))
            if cand == old:
                continue
            fr_o = Counter(figrefs(old)); fr_c = Counter(figrefs(cand))
            ci_o = sorted(citations(old)); ci_c = sorted(citations(cand))
            if fr_o != fr_c or ci_o != ci_c:
                print("=" * 20, "view", view.index, "kind", view.kind)
                print("OLD figrefs:", dict(fr_o))
                print("NEW figrefs:", dict(fr_c))
                if ci_o != ci_c:
                    print("OLD citations:", ci_o)
                    print("NEW citations:", ci_c)
                print("OLD:", old[:400])
                print("NEW:", cand[:400])
finally:
    local_model.shutdown()
