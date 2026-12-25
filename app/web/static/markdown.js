/* Safe DOM-only markdown renderer: never assigns innerHTML. */
(function () {
  function appendInline(parent, text) {
    const tokenRe = /(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\))/g;
    let lastIndex = 0;
    let match;
    while ((match = tokenRe.exec(text)) !== null) {
      if (match.index > lastIndex) {
        parent.appendChild(document.createTextNode(text.slice(lastIndex, match.index)));
      }
      const token = match[0];
      if (token.startsWith("`")) {
        const code = document.createElement("code");
        code.textContent = token.slice(1, -1);
        parent.appendChild(code);
      } else if (token.startsWith("**")) {
        const strong = document.createElement("strong");
        strong.textContent = token.slice(2, -2);
        parent.appendChild(strong);
      } else if (token.startsWith("*")) {
        const em = document.createElement("em");
        em.textContent = token.slice(1, -1);
        parent.appendChild(em);
      } else if (token.startsWith("[")) {
        const link = document.createElement("a");
        link.textContent = match[2];
        link.href = match[3];
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        parent.appendChild(link);
      }
      lastIndex = tokenRe.lastIndex;
    }
    if (lastIndex < text.length) {
      parent.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
  }

  function renderMarkdown(container, markdown) {
    container.textContent = "";
    const lines = String(markdown || "").replace(/\r\n/g, "\n").split("\n");
    let listEl = null;
    let listType = null;
    let codeBlock = null;
    let paragraph = [];

    function flushParagraph() {
      if (!paragraph.length) return;
      const p = document.createElement("p");
      appendInline(p, paragraph.join(" "));
      container.appendChild(p);
      paragraph = [];
    }

    function flushList() {
      if (listEl) {
        container.appendChild(listEl);
        listEl = null;
        listType = null;
      }
    }

    for (const line of lines) {
      if (line.trim().startsWith("```")) {
        flushParagraph();
        flushList();
        if (codeBlock) {
          container.appendChild(codeBlock);
          codeBlock = null;
        } else {
          codeBlock = document.createElement("pre");
          const inner = document.createElement("code");
          codeBlock.appendChild(inner);
        }
        continue;
      }
      if (codeBlock) {
        const inner = codeBlock.firstChild;
        inner.textContent += (inner.textContent ? "\n" : "") + line;
        continue;
      }
      const ulMatch = line.match(/^\s*[-*]\s+(.+)$/);
      const olMatch = line.match(/^\s*\d+\.\s+(.+)$/);
      if (ulMatch || olMatch) {
        flushParagraph();
        const wanted = ulMatch ? "ul" : "ol";
        if (listType !== wanted) {
          flushList();
          listEl = document.createElement(wanted);
          listType = wanted;
        }
        const li = document.createElement("li");
        appendInline(li, (ulMatch || olMatch)[1]);
        listEl.appendChild(li);
        continue;
      }
      if (!line.trim()) {
        flushParagraph();
        flushList();
        continue;
      }
      flushList();
      paragraph.push(line.trim());
    }
    flushParagraph();
    flushList();
    if (codeBlock) container.appendChild(codeBlock);
  }

  window.renderSafeMarkdown = renderMarkdown;
})();
