import React from "react"
import { faker } from "@faker-js/faker/locale/en"
import { factories } from "api/test-utils"
import {
  CourseResourceCertificationTypeCodeEnum,
  CourseResourceDeliveryInnerCodeEnum,
  ResourceTypeEnum,
} from "api"
import type { LearningResource } from "api"
import { RiFileCopy2Line } from "@remixicon/react"
import { LocalDate } from "ol-utilities"
import { renderWithTheme, screen } from "@/test-utils"
import { learningResourceCardContent } from "./learningResourceCardContent"

const {
  course,
  program,
  resource,
  video,
  podcastEpisode,
  podcast,
  learningPath,
  run: makeRun,
  contentFile,
} = factories.learningResources

/** A type that keeps its name: the factories pick one at random. */
const professional = {
  code: CourseResourceCertificationTypeCodeEnum.Professional,
  name: "Professional Certificate",
}

describe("learningResourceCardContent", () => {
  test("Maps the title, type label, and language", () => {
    const language = faker.lorem.word()
    const resource = course({ runs: [makeRun({ languages: [language] })] })

    const content = learningResourceCardContent(resource)

    expect(content.title).toBe(resource.title)
    expect(content.typeLabel).toBe(resource.resource_category)
    expect(content.lang).toBe(language)
  })

  test("Names the parent course when the resource has one", () => {
    const file = contentFile({
      run_title: faker.lorem.words(),
      course_number: [faker.lorem.word()],
    })
    const resource = video({ content_files: [file] })

    expect(learningResourceCardContent(resource).parentCourseName).toBe(
      `${file.course_number?.[0]}: ${file.run_title}`,
    )
  })

  test("Uses the resource's image over its content file's", () => {
    const resource = video({
      content_files: [contentFile({ image_src: faker.image.url() })],
    })

    expect(learningResourceCardContent(resource).imageSrc).toBe(
      resource.image?.url,
    )
  })

  test("Falls back to the content file's image when the resource has none", () => {
    const file = contentFile({ image_src: faker.image.url() })
    const resource = video({ image: null, content_files: [file] })

    expect(learningResourceCardContent(resource).imageSrc).toBe(file.image_src)
  })

  test("Documents, and only documents, get the document placeholder icon", () => {
    expect(
      learningResourceCardContent(
        resource({ resource_type: ResourceTypeEnum.Document }),
      ).placeholderIcon,
    ).toEqual(<RiFileCopy2Line />)
    expect(learningResourceCardContent(video()).placeholderIcon).toBeUndefined()
  })

  describe("metadata", () => {
    const online = [
      { code: CourseResourceDeliveryInnerCodeEnum.Online, name: "Online" },
    ]

    test("A course lists its start date and format, in that order", () => {
      const run = makeRun({ start_date: faker.date.future().toISOString() })
      const resource = course({
        runs: [run],
        best_run_id: run.id,
        delivery: online,
      })

      expect(learningResourceCardContent(resource).metadata).toEqual([
        {
          label: "Starts",
          value: <LocalDate date={run.start_date} format="MMM D, YYYY" />,
        },
        { label: "Format", value: "Online" },
      ])
    })

    test("A learning path lists its item count", () => {
      const resource = learningPath({ delivery: online })

      expect(learningResourceCardContent(resource).metadata).toEqual([
        { label: "Items", value: resource.learning_path.item_count },
      ])
    })

    test("A type this client doesn't know has no metadata", () => {
      const resource = {
        ...course({ delivery: online }),
        resource_type: "new_type",
      } as unknown as LearningResource

      expect(learningResourceCardContent(resource).metadata).toEqual([])
    })

    test.each([
      { type: "program", makeResource: program, shown: true },
      { type: "video", makeResource: video, shown: false },
      { type: "podcast episode", makeResource: podcastEpisode, shown: false },
      { type: "podcast", makeResource: podcast, shown: false },
    ])("A $type shows its format: $shown", ({ makeResource, shown }) => {
      const resource = makeResource({ delivery: online })

      expect(
        learningResourceCardContent(resource).metadata.some(
          (item) => item.label === "Format",
        ),
      ).toBe(shown)
    })

    test.each([
      video({ video: { duration: "PT12M20S" } }),
      podcastEpisode({ podcast_episode: { duration: "PT12M" } }),
    ])("A $resource_type lists its duration", (resource) => {
      const duration = learningResourceCardContent(resource).metadata.find(
        (item) => item.label === "Duration",
      )
      const { container } = renderWithTheme(<>{duration?.value}</>)

      // the short form for sight, the words for screen readers
      expect(screen.getByText("12 min")).toHaveAttribute("aria-hidden", "true")
      expect(container).toHaveTextContent("12 minutes")
    })

    test("No duration without duration data", () => {
      const resource = video({ video: { duration: "" } })

      expect(
        learningResourceCardContent(resource).metadata.map(
          (item) => item.label,
        ),
      ).not.toContain("Duration")
    })

    test("Anytime availability starts 'Anytime'", () => {
      const resource = course({ availability: "anytime" })

      expect(learningResourceCardContent(resource).metadata).toEqual([
        { label: "Starts", value: "Anytime" },
      ])
    })

    test("Omits items whose data is missing", () => {
      expect(learningResourceCardContent(course()).metadata).toEqual([])
    })
  })

  describe("price", () => {
    test("Paid with a certificate: the price on a dark panel, with the certificate type", () => {
      const resource = course({
        free: false,
        certification: true,
        certification_type: professional,
        resource_prices: [{ amount: "250", currency: "USD" }],
      })

      expect(learningResourceCardContent(resource).price).toEqual({
        tone: "dark",
        primary: "$250",
        certificate: resource.certification_type.name,
      })
    })

    test("Paid without a certificate has no certificate line", () => {
      const resource = course({ free: false, certification: false })

      expect(
        learningResourceCardContent(resource).price.certificate,
      ).toBeUndefined()
    })

    test("Paid with an unnamed certificate type reads 'Certificate'", () => {
      const paid = course({
        free: false,
        certification: true,
        certification_type: professional,
      })
      const resource = {
        ...paid,
        certification_type: { ...paid.certification_type, name: "" },
      }

      expect(learningResourceCardContent(resource).price.certificate).toBe(
        "Certificate",
      )
    })

    test("Free with a priced certificate names the certificate type and price", () => {
      const resource = course({
        free: true,
        certification: true,
        certification_type: professional,
        resource_prices: [
          { amount: "0", currency: "USD" },
          { amount: "50", currency: "USD" },
        ],
      })

      expect(learningResourceCardContent(resource).price).toEqual({
        tone: "light",
        primary: "Free",
        certificate: resource.certification_type.name,
        certificatePrice: "$50",
      })
    })

    test("Free with an unpriced certificate names the certificate type", () => {
      const resource = course({
        free: true,
        certification: true,
        certification_type: professional,
        resource_prices: [{ amount: "0", currency: "USD" }],
      })

      expect(learningResourceCardContent(resource).price).toEqual({
        tone: "light",
        primary: "Free",
        certificate: resource.certification_type.name,
      })
    })

    test.each([
      {
        free: false,
        amounts: ["250"],
        price: { tone: "dark", primary: "$250", certificate: "Certificate" },
      },
      {
        free: true,
        amounts: ["0", "50"],
        price: {
          tone: "light",
          primary: "Free",
          certificate: "Certificate",
          certificatePrice: "$50",
        },
      },
    ])(
      "A certificate of completion reads 'Certificate' (free: $free)",
      ({ free, amounts, price }) => {
        const resource = course({
          free,
          certification: true,
          certification_type: {
            code: CourseResourceCertificationTypeCodeEnum.Completion,
            name: "Certificate of Completion",
          },
          resource_prices: amounts.map((amount) => ({
            amount,
            currency: "USD",
          })),
        })

        expect(learningResourceCardContent(resource).price).toEqual(price)
      },
    )

    test("Free with an open license says so", () => {
      const resource = course({
        free: true,
        certification: false,
        license_cc: true,
      })

      expect(learningResourceCardContent(resource).price).toEqual({
        tone: "light",
        primary: "Free",
        license: "Open license",
      })
    })

    test("Free with a certificate and an open license shows both", () => {
      const resource = course({
        free: true,
        certification: true,
        certification_type: professional,
        license_cc: true,
        resource_prices: [
          { amount: "0", currency: "USD" },
          { amount: "50", currency: "USD" },
        ],
      })

      expect(learningResourceCardContent(resource).price).toEqual({
        tone: "light",
        primary: "Free",
        certificate: resource.certification_type.name,
        certificatePrice: "$50",
        license: "Open license",
      })
    })

    test("Free with neither certificate nor license reads 'Free'", () => {
      const resource = course({ free: true, certification: false })

      expect(learningResourceCardContent(resource).price).toEqual({
        tone: "light",
        primary: "Free",
      })
    })
  })

  describe("Practice problems", () => {
    const { documentResource, practiceProblem } = factories.learningResources
    const problemResource = (
      overrides: Partial<ReturnType<typeof practiceProblem>> = {},
      image: ReturnType<typeof documentResource>["image"] = null,
    ) =>
      documentResource({
        free: true,
        image,
        content_files: [],
        practice_problem: practiceProblem({
          document_title: "Problem set 2",
          number: "3",
          topics: ["Kinematics"],
          parts: [
            { label: "a", body: "Find $v$." },
            { label: "b", body: "Find $x$." },
          ],
          ...overrides,
        }),
      })

    test("Have no price panel", () => {
      expect(learningResourceCardContent(problemResource()).price).toEqual({
        tone: "neutral",
      })
    })

    test("List their parts instead of a start date or format", () => {
      expect(learningResourceCardContent(problemResource()).metadata).toEqual([
        { label: "Parts", value: 2 },
      ])
      expect(
        learningResourceCardContent(problemResource({ parts: [] })).metadata,
      ).toEqual([])
    })

    test("Without a figure, show their problem set and topic or number", () => {
      expect(
        learningResourceCardContent(problemResource()).placeholderDetails,
      ).toEqual({ label: "Problem set 2", value: "Kinematics" })
      expect(
        learningResourceCardContent(problemResource({ topics: [] }))
          .placeholderDetails,
      ).toEqual({ label: "Problem set 2", value: "Problem 3" })
    })

    test("With a figure, show it", () => {
      const resource = problemResource(
        {},
        factories.learningResources.image({ url: "https://x/fig.png" }),
      )
      const content = learningResourceCardContent(resource)
      expect(content.imageSrc).toBe("https://x/fig.png")
    })

    test("Other documents keep their price and no details", () => {
      const content = learningResourceCardContent(
        documentResource({ free: true, practice_problem: null }),
      )
      expect(content.price.primary).toBe("Free")
      expect(content.placeholderDetails).toBeUndefined()
    })
  })
})
