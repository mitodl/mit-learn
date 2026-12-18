import type React from "react"
import { factories } from "api/mitxonline-test-utils"
import { DisplayModeEnum } from "@mitodl/mitxonline-api-axios/v2"
import type {
  CourseRunProductPurchasableObject,
  ProgramProductPurchasableObject,
} from "@mitodl/mitxonline-api-axios/v0"
import { formatMoney } from "@/app-pages/ReceiptPage/receiptUtils"
import { coursePageView, programPageView } from "@/common/urls"
import { basketItemSummaryContent } from "./basketItemSummaryContent"

const basketItem = (
  purchasable:
    CourseRunProductPurchasableObject | ProgramProductPurchasableObject,
) =>
  factories.baskets.basketItem({
    product: factories.baskets.product({ purchasable_object: purchasable }),
  })

/** What a course needs for its Learn page to be live. */
const LIVE_COURSE = { include_in_learn_catalog: true, page: { live: true } }
/** What a program needs for its Learn page to be live. */
const LIVE_PROGRAM = {
  live: true,
  page: { live: true, include_in_learn_catalog: true },
}

describe("basketItemSummaryContent", () => {
  test("a course run links to its course, starting when the basket's run does", () => {
    const bestRun = factories.courses.courseRun()
    // In the future, so the start is the run's date rather than "Anytime".
    const basketRun = factories.courses.courseRun({
      start_date: "2030-03-04T12:00:00Z",
    })
    const course = factories.courses.course({
      ...LIVE_COURSE,
      courseruns: [bestRun, basketRun],
    })
    const item = basketItem(
      factories.baskets.courseRunPurchasable({
        id: basketRun.id,
        course: { title: course.title },
      }),
    )

    const content = basketItemSummaryContent(item, course)

    expect(content).toMatchObject({
      title: course.title,
      href: coursePageView(course.readable_id),
      eyebrow: "Course",
      visual: { kind: "image", src: course.page?.feature_image_src },
      price: {
        amount: formatMoney(item.product.price),
        badges: [{ text: "Certificate track", strong: true }],
      },
    })
    const [starts] = content.details ?? []
    expect(starts.label).toBe("Starts")
    expect(
      (starts.value as React.ReactElement<{ date: string }>).props.date,
    ).toBe(basketRun.start_date)
  })

  test("a program shown as a program links to its program page", () => {
    const program = factories.programs.program({
      ...LIVE_PROGRAM,
      availability: "anytime",
    })
    const item = basketItem(
      factories.baskets.programPurchasable({ title: program.title }),
    )

    expect(basketItemSummaryContent(item, program)).toMatchObject({
      title: program.title,
      href: programPageView({
        readable_id: program.readable_id,
        display_mode: program.display_mode,
      }),
      eyebrow: "Program",
      details: [{ label: "Starts", value: "Anytime" }],
    })
  })

  test("a program shown as a course is labeled and linked as one", () => {
    const program = factories.programs.program({
      ...LIVE_PROGRAM,
      display_mode: DisplayModeEnum.Course,
    })
    const item = basketItem(factories.baskets.programPurchasable())

    const content = basketItemSummaryContent(item, program)

    expect(content.eyebrow).toBe("Course")
    expect(content.href).toBe(`/courses/p/${program.readable_id}`)
  })

  test.each([
    {
      name: "a course whose page isn't live",
      resource: () =>
        factories.courses.course({ ...LIVE_COURSE, page: { live: false } }),
    },
    {
      name: "a course with no page",
      resource: () => factories.courses.course({ ...LIVE_COURSE, page: null }),
    },
    {
      name: "a course not in the Learn catalog",
      resource: () =>
        factories.courses.course({
          ...LIVE_COURSE,
          include_in_learn_catalog: false,
        }),
    },
    {
      name: "a program that isn't live",
      resource: () =>
        factories.programs.program({ ...LIVE_PROGRAM, live: false }),
    },
    {
      name: "a program not in the Learn catalog",
      resource: () =>
        factories.programs.program({
          ...LIVE_PROGRAM,
          page: { ...LIVE_PROGRAM.page, include_in_learn_catalog: false },
        }),
    },
    {
      name: "a program whose page isn't live",
      resource: () =>
        factories.programs.program({
          ...LIVE_PROGRAM,
          page: { ...LIVE_PROGRAM.page, live: false },
        }),
    },
  ])("$name has no link", ({ resource }) => {
    const item = basketItem(factories.baskets.courseRunPurchasable())

    expect(basketItemSummaryContent(item, resource()).href).toBeUndefined()
  })

  test("an item without a feature image leaves the card's default image", () => {
    const course = factories.courses.course({ page: null })
    const item = basketItem(factories.baskets.courseRunPurchasable())

    expect(basketItemSummaryContent(item, course).visual).toEqual({
      kind: "image",
      src: null,
    })
  })
})
