-- Pandoc filter for the toki white paper (see ../BUILD.md).
--
-- 1. A figure (an image alone in a paragraph) followed by a paragraph that is all emphasis
--    and starts "Figure" becomes <figure>: the SVG file inlined, that paragraph as its
--    <figcaption>. The SVG carries its own <title> and <desc> as alt text.
-- 2. A paragraph that is all emphasis and starts "Table", right before a table, becomes that
--    table's caption.
-- 3. A link to a file in the repository (not http(s), not #) keeps its text and loses its
--    target, since the HTML and PDF are read away from the repository.

local function caption_of(block, word)
  if block and block.t == "Para" and #block.content == 1 and block.content[1].t == "Emph" then
    local text = pandoc.utils.stringify(block.content[1])
    if text:sub(1, #word) == word then
      return block.content[1].content
    end
  end
  return nil
end

local function figure_image(block)
  if block.t == "Figure" then
    local img = nil
    block:walk({ Image = function(i) img = i end })
    return img
  end
  if block.t == "Para" and #block.content == 1 and block.content[1].t == "Image" then
    return block.content[1]
  end
  return nil
end

local function inline_svg(path)
  local f = assert(io.open(path, "r"), "cannot read " .. path)
  local svg = f:read("a")
  f:close()
  svg = svg:gsub("<%?xml.-%?>%s*", "")
  -- Let CSS size the drawing from its viewBox.
  svg = svg:gsub("(<svg[^>]-)%s+width=\"%d+\"", "%1", 1)
  svg = svg:gsub("(<svg[^>]-)%s+height=\"%d+\"", "%1", 1)
  return svg
end

local function html(inlines)
  return pandoc.write(pandoc.Pandoc({ pandoc.Plain(inlines) }), "html")
end

function Blocks(blocks)
  local out = pandoc.List()
  local i = 1
  while i <= #blocks do
    local b = blocks[i]
    local img = figure_image(b)
    local fig_caption = img and caption_of(blocks[i + 1], "Figure")
    local tbl_caption = caption_of(b, "Table")
    if img and fig_caption then
      local src = img.src:gsub("^%./", "")
      local number = pandoc.utils.stringify(fig_caption):match("^Figure (%d+)")
      out:insert(pandoc.RawBlock("html",
        (number and '<figure id="figure-' .. number .. '">\n' or "<figure>\n") ..
        inline_svg(src) ..
        "\n<figcaption>" .. html(fig_caption) .. "</figcaption>\n</figure>"))
      i = i + 2
    elseif tbl_caption and blocks[i + 1] and blocks[i + 1].t == "Table" then
      local t = blocks[i + 1]
      t.caption = { long = { pandoc.Plain(tbl_caption) } }
      out:insert(t)
      i = i + 2
    else
      out:insert(b)
      i = i + 1
    end
  end
  return out
end

function Link(link)
  local target = link.target
  if not target:match("^https?:") and not target:match("^#") and not target:match("^mailto:") then
    return link.content
  end
end
