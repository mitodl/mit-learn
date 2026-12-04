import DOMPurify from "isomorphic-dompurify"
import { collapseWhitespace } from "@/common/utils"

// A string containing neither of these has no tag to strip and no entity to
// decode, so sanitizing it is a round trip. Both characters matter: guarding on
// `<` alone would send "Tom &amp; Jerry" down the fast path and leave the entity
// undecoded.
const MARKUP_OR_ENTITY = /[<&]/

/**
 * Elements that end a line of text. Without a space on each side of them,
 * "First" and "Second" in adjacent paragraphs run together once the tags are
 * gone.
 *
 * Compared against a lowercased `nodeName`. A DOM reports HTML element names in
 * uppercase (`"P"`) but preserves case for foreign content (`"foreignObject"`),
 * so matching the raw value would silently match nothing here and drop every
 * boundary.
 */
const BLOCK_ELEMENTS = new Set([
  "blockquote",
  "br",
  "div",
  "h1",
  "h2",
  "h3",
  "h4",
  "h5",
  "h6",
  "li",
  "p",
  "pre",
  "td",
  "th",
  "tr",
])

/**
 * How far the walk follows the tree.
 *
 * Real descriptions are nowhere near it: across 500 pulled from the production
 * API the deepest nests 4 levels and the 99th percentile is also 4. Anything
 * reaching this is malformed or hostile rather than elaborate, and its
 * remaining text is not a page description.
 *
 * Reaching the cap stops the descent rather than throwing. What has already
 * been collected still renders, so one over-nested element costs a few words
 * instead of the page's whole tag set -- `safeGenerateMetadata` would catch a
 * throw here and fall back to the default title as well as the default
 * description.
 */
const MAX_DEPTH = 25

const TEXT_NODE = 3

/**
 * Depth-first concatenation of every text node, with a space on both sides of a
 * block.
 *
 * The spaces are emitted while walking rather than by rewriting the markup
 * before it is parsed. A pre-pass cannot know where the parser will put the
 * text: `<table>loose<tr><td>A</td></tr></table>` has its stray text
 * foster-parented out in front of the table, so a space written after `</td>`
 * stays behind inside it and "loose" and "A" come out mashed together. Opening
 * a block is a boundary for the same reason -- the text it has to be separated
 * from may be a preceding sibling rather than a parent, which is the case in
 * descriptions that open with a bare lead-in line and no closing tag before the
 * first paragraph.
 *
 * Nothing is skipped by name. DOMPurify has already dropped the elements whose
 * contents are not prose (script, style, title, iframe and the rest of its
 * FORBID_CONTENTS set) before this sees the tree.
 */
const collectText = (node: Node, out: string[], depth: number): void => {
  if (node.nodeType === TEXT_NODE) {
    out.push(node.nodeValue ?? "")
    return
  }
  const isBlock = BLOCK_ELEMENTS.has(node.nodeName.toLowerCase())
  if (isBlock) out.push(" ")
  if (depth < MAX_DEPTH) {
    for (const child of Array.from(node.childNodes)) {
      collectText(child, out, depth + 1)
    }
  }
  if (isBlock) out.push(" ")
}

/**
 * Converts a sanitized-HTML string (e.g. a resource `description`) to plain
 * text suitable for contexts that must not contain markup, like <meta
 * name="description">, og:description, and twitter:description. Strips all
 * tags and decodes entities (&amp; -> &), inserting a space at block-level
 * boundaries so adjacent paragraphs and list items don't get mashed together
 * once their tags are removed.
 *
 * RETURN_DOM_FRAGMENT gives back real DOM nodes rather than a serialized HTML
 * string, so the walk can read text and insert boundaries from the tree; a
 * serialized-string result stays HTML-escaped, since it is meant to be
 * re-inserted as HTML.
 *
 * `standardizeMetadata` calls this on every server-rendered page, so the
 * markup-free fast path matters: it skips sanitizing entirely for descriptions
 * that contain no tag and no entity (the default "Learn with MIT" among them).
 * On the server `isomorphic-dompurify` is jsdom, so a call is not cheap.
 */
const htmlToPlainText = (html: string): string => {
  if (!html) return ""
  if (!MARKUP_OR_ENTITY.test(html)) return collapseWhitespace(html)
  const fragment = DOMPurify.sanitize(html, { RETURN_DOM_FRAGMENT: true })
  // Null when sanitizing bails out rather than returning a tree: a document
  // removed whole (`<frameset><frame></frameset>`), or markup nested past what
  // the parser will carry. Reading a property off it is how this threw before.
  if (!fragment) return ""
  const out: string[] = []
  collectText(fragment, out, 0)
  return collapseWhitespace(out.join(""))
}

export { htmlToPlainText }
