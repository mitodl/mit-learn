import { factories } from "api/test-utils"
import { ResourceTypeEnum } from "api"
import type { EventFeedItem } from "api/v0"
import { learningResourceCardContent } from "../ResourceCard/learningResourceCardContent"
import {
  eventContent,
  learningResourceContent,
  toPrice,
} from "./summaryCardAdapters"

describe("toPrice", () => {
  test("a panel with no lines is no price", () => {
    expect(toPrice({ tone: "neutral" })).toBeUndefined()
  })

  test("a paid offering's certificate is a strong badge with the strong emphasis", () => {
    const price = toPrice({
      tone: "dark",
      primary: "$3,750",
      certificate: "Professional Certificate",
    })
    expect(price).toEqual({
      amount: "$3,750",
      emphasis: "strong",
      badges: [
        expect.objectContaining({
          text: "Professional Certificate",
          strong: true,
        }),
      ],
    })
  })

  test("a free offering keeps plain badges, with the certificate's price", () => {
    const price = toPrice({
      tone: "light",
      primary: "Free",
      certificate: "Certificate",
      certificatePrice: "$49",
      license: "Open license",
    })
    expect(price?.emphasis).toBe("subtle")
    expect(price?.badges).toEqual([
      expect.objectContaining({ text: "Certificate: $49", strong: false }),
      { text: "Open license" },
    ])
  })
})

describe("learningResourceContent", () => {
  test("takes its text and price from what resource cards show", () => {
    const resource = factories.learningResources.course()
    const card = learningResourceCardContent(resource)
    const content = learningResourceContent(resource)
    expect(content.title).toBe(resource.title)
    expect(content.href).toBe(resource.learn_url)
    expect(content.eyebrow).toBe(card.typeLabel)
    expect(content.details).toEqual(card.metadata)
    expect(content.price).toEqual(toPrice(card.price))
  })

  test("videos get a play button", () => {
    const video = factories.learningResources.resource({
      resource_type: ResourceTypeEnum.Video,
      image: { url: "https://example.com/v.jpg" },
    })
    expect(learningResourceContent(video).visual).toEqual(
      expect.objectContaining({ kind: "image", playable: true }),
    )
  })
})

describe("eventContent", () => {
  test("leads with the event's date and has no price", () => {
    // The factory is typed as any feed item; this one is always an event.
    const item = factories.newsEvents.eventItem() as EventFeedItem
    const content = eventContent(item)
    expect(content.eyebrow).toBe("Event")
    expect(content.price).toBeUndefined()
    expect(content.visual).toEqual({
      kind: "date",
      date: item.event_details?.event_datetime,
    })
  })
})
