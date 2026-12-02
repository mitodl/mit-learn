import DOMPurify from "isomorphic-dompurify"
import { htmlToPlainText } from "./htmlToPlainText"

describe("htmlToPlainText", () => {
  it("strips tags and decodes entities", () => {
    expect(htmlToPlainText("<p>Daryl Morey &amp; Jessica Gelman</p>")).toBe(
      "Daryl Morey & Jessica Gelman",
    )
  })

  it("keeps a space between adjacent block-level elements", () => {
    expect(htmlToPlainText("<p>First</p><p>Second</p>")).toBe("First Second")
  })

  it("keeps a space where a <br> separates lines", () => {
    expect(htmlToPlainText("Line one<br>Line two")).toBe("Line one Line two")
  })

  it("keeps a space between adjacent table cells", () => {
    expect(
      htmlToPlainText("<table><tr><td>A</td><td>B</td></tr></table>"),
    ).toBe("A B")
  })

  it("keeps a space after a blockquote or pre block", () => {
    expect(
      htmlToPlainText("<blockquote>Quote</blockquote><pre>Code</pre>Text"),
    ).toBe("Quote Code Text")
  })

  it("strips links but keeps their text", () => {
    expect(
      htmlToPlainText('<p><a href="https://ocw.mit.edu">OCW</a> resources</p>'),
    ).toBe("OCW resources")
  })

  it("leaves plain text unchanged", () => {
    expect(htmlToPlainText("Just plain text")).toBe("Just plain text")
  })

  it("returns an empty string for empty input", () => {
    expect(htmlToPlainText("")).toBe("")
  })

  it("decodes entities in text that has no tags", () => {
    expect(htmlToPlainText("Tom &amp; Jerry")).toBe("Tom & Jerry")
  })

  it("collapses whitespace in text that has no tags or entities", () => {
    expect(htmlToPlainText("  Spaced   out\n\ttext  ")).toBe("Spaced out text")
  })

  it("leaves a bare > in markup-free text alone", () => {
    expect(htmlToPlainText("2 > 1")).toBe("2 > 1")
  })

  it("keeps a bare > that appears as text inside markup", () => {
    expect(htmlToPlainText("<p>2 &gt; 1 and 3 &lt; 4</p>")).toBe(
      "2 > 1 and 3 < 4",
    )
  })

  it("ends a tag at the quote, not at a > inside an attribute value", () => {
    expect(htmlToPlainText('<p title="a>b">visible</p>')).toBe("visible")
  })

  it("recovers from unclosed tags", () => {
    expect(htmlToPlainText("<p>Unclosed paragraph")).toBe("Unclosed paragraph")
  })

  it("drops comments", () => {
    expect(htmlToPlainText("<!-- a comment -->Visible")).toBe("Visible")
  })

  // Block boundaries are emitted from the tree, on entering a block as well as
  // leaving it, because the parser moves text a pre-pass cannot anticipate.
  describe("block boundaries", () => {
    // Real catalogue descriptions open with a bare lead-in line and no closing
    // tag before the first paragraph.
    it("separates text from a following opening block tag", () => {
      expect(htmlToPlainText("LEAD IN<p>Body text</p>")).toBe(
        "LEAD IN Body text",
      )
    })

    // Stray text in a table is foster-parented out of it, so a space written
    // after </td> would stay inside the table and miss the join. Which side the
    // text lands on is the DOM.s business and differs between jsdom versions --
    // jest.s environment is not the one the server runs -- so this asserts the
    // separation, which is the contract, rather than the order, which is not.
    it("separates foster-parented table text from the cells", () => {
      const result = htmlToPlainText("<table>loose<tr><td>A</td></tr></table>")
      expect(result).not.toMatch(/looseA|Aloose/)
      expect(result.split(/\s+/).sort()).toEqual(["A", "loose"])
    })
  })

  // Containment is DOMPurify's: these are its FORBID_CONTENTS set, asserted
  // here so a sanitizer upgrade that changes the set is visible.
  describe("non-prose elements", () => {
    it.each([
      ["annotation-xml"],
      ["desc"],
      ["foreignobject"],
      ["iframe"],
      ["noembed"],
      ["noframes"],
      ["script"],
      ["style"],
      ["title"],
      ["xmp"],
    ])("drops the contents of <%s>", (tag) => {
      expect(htmlToPlainText(`<${tag}>hidden</${tag}>Visible`)).toBe("Visible")
    })

    // Legacy raw-text element: everything after the open tag is its content.
    it("drops everything after <plaintext>", () => {
      expect(htmlToPlainText("<plaintext>hidden</plaintext>Visible")).toBe("")
    })

    it.each([["svg"], ["math"], ["audio"], ["video"], ["thead"], ["noscript"]])(
      "keeps the text inside <%s>",
      (tag) => {
        expect(htmlToPlainText(`<${tag}>kept</${tag}>Visible`)).toBe(
          "keptVisible",
        )
      },
    )

    // Inside <svg>, `title` and `desc` are the graphic's accessible name and
    // description rather than metadata, and their text is kept.
    it.each([["desc"], ["title"]])("keeps the text of <svg><%s>", (tag) => {
      expect(htmlToPlainText(`<svg><${tag}>kept</${tag}></svg>After`)).toBe(
        "keptAfter",
      )
    })

    it("drops embedded HTML in <svg><foreignObject>", () => {
      expect(
        htmlToPlainText(
          "<svg><foreignObject>hidden</foreignObject></svg>After",
        ),
      ).toBe("After")
    })
  })

  // Descriptions are scraped from third parties, so the input is hostile.
  describe("hostile input", () => {
    it.each([
      ["a script element", "<script>alert(1)</script>", ""],
      ["an event-handler attribute", "<img src=x onerror=alert(1)>", ""],
      ["an svg onload", "<svg/onload=alert(1)>", ""],
      ["a javascript: iframe", '<iframe src="javascript:x">t</iframe>', ""],
      ["a comment breakout", "<!--><script>alert(1)</script>", ""],
      [
        "an inline handler around text",
        '<p onmouseover="x()">text</p>',
        "text",
      ],
    ])("drops %s", (_label, input, expected) => {
      expect(htmlToPlainText(input)).toBe(expected)
    })

    it("yields nothing from the noscript mutation-XSS probe", () => {
      expect(
        htmlToPlainText(
          '<noscript><p title="</noscript><img src=x onerror=alert(1)>">',
        ),
      ).toBe("")
    })

    // Entity-encoded markup decodes to literal angle brackets. That is inert in
    // a <meta> content attribute, which React escapes, and this test exists so
    // the property is explicit rather than assumed by a future caller.
    it("decodes entity-encoded markup to inert literal text", () => {
      expect(htmlToPlainText("&lt;script&gt;alert(1)&lt;/script&gt;")).toBe(
        "<script>alert(1)</script>",
      )
    })
  })

  // The deepest description in a 500-item sample from the production API nests
  // 4 levels, so a document reaching the cap is malformed or hostile.
  describe("depth cap", () => {
    const nest = (depth: number, text: string) =>
      "<div>".repeat(depth) + text + "</div>".repeat(depth)

    it("reads text well below the cap", () => {
      expect(htmlToPlainText(nest(20, "deep"))).toBe("deep")
    })

    it("stops descending past the cap instead of throwing", () => {
      expect(htmlToPlainText(`${nest(100, "buried")}<p>visible</p>`)).toBe(
        "visible",
      )
    })

    it("yields no text when sanitizing drops the document whole", () => {
      expect(htmlToPlainText("<frameset><frame></frameset>After")).toBe("")
    })
  })

  // Avoiding the sanitize call is the fast path's actual contract, and no
  // assertion on the return value can pin it -- DOMPurify round-trips
  // markup-free input unchanged, so an output-only test passes either way.
  describe("markup-free fast path", () => {
    let sanitize: jest.SpyInstance

    beforeEach(() => {
      sanitize = jest.spyOn(DOMPurify, "sanitize")
    })

    afterEach(() => {
      sanitize.mockRestore()
    })

    it.each([
      ["plain text", "Just plain text"],
      ["the default site description", "Learn with MIT"],
      ["a bare greater-than", "2 > 1"],
      ["text needing whitespace collapsing", "  Spaced   out\n\ttext  "],
    ])("does not sanitize %s", (_label, input) => {
      htmlToPlainText(input)
      expect(sanitize).not.toHaveBeenCalled()
    })

    // The other direction: widening the guard so entities or tags skip
    // sanitizing would be a correctness bug, not an optimisation.
    it.each([
      ["tags", "<p>Hello</p>"],
      ["entities", "Tom &amp; Jerry"],
    ])("still sanitizes input containing %s", (_label, input) => {
      htmlToPlainText(input)
      expect(sanitize).toHaveBeenCalled()
    })
  })
})
