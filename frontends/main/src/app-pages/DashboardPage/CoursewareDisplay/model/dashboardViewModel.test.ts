import {
  LanguageEnum,
  VariantIndustryEnum,
  VariantLengthEnum,
  type SupportedVariant,
} from "@mitodl/mitxonline-api-axios/v0"
import { DisplayModeEnum } from "@mitodl/mitxonline-api-axios/v2"
import { type BaseCourseRun } from "@mitodl/mitxonline-api-axios/v3"
import { factories, RequirementTreeBuilder } from "api/mitxonline-test-utils"
import {
  assembleHomeCardList,
  bucketAndSortHomeEnrollments,
  buildCourseEntry,
  buildRequirementSections,
  buildVariantKey,
  buildVariantLabel,
  enrollmentCourseIsInPrograms,
  filterVariantSiblings,
  getCollectionFirstCoursesInDisplayOrder,
  getCourseDetailsLink,
  getModuleCourseIdsFromPrograms,
  excludeProgramsCompletedInContracts,
  getNonContractProgramEnrollments,
  getProgramCoursesInContractOrder,
  getProgramDetailsLink,
  getRenderableContractCollections,
  getSortedStandaloneContractPrograms,
  getTopLevelProgramEnrollments,
  groupCourseRunEnrollmentsByCourseId,
  groupModuleCoursesByProgramId,
  groupProgramEnrollmentsByProgramId,
  isNonContractEnrollment,
  isProgramAsCourse,
  pickDisplayedHomeEnrollments,
  programHasContractRuns,
  resolveDisplayedRunAndEnrollment,
  selectBestEnrollment,
  selectVariantRunForCourse,
  sortVariants,
  v2ProgramHasLiveProductPage,
} from "./dashboardViewModel"
import type {
  RequirementSection,
  RequirementSectionItem,
} from "./dashboardViewModel"

const daysFromNow = (days: number) =>
  new Date(Date.now() + days * 24 * 60 * 60 * 1000).toISOString()

describe("dashboardViewModel", () => {
  describe("selectBestEnrollment", () => {
    test("returns null when there are no matching course enrollments", () => {
      const course = factories.courses.course({
        courseruns: [factories.courses.courseRun({ id: 1 })],
      })
      const enrollments = [
        factories.enrollment.courseEnrollment({ run: { id: 999 } }),
      ]

      expect(selectBestEnrollment(course, enrollments)).toBeNull()
    })

    test("ignores certificates when choosing the displayed run", () => {
      const endedRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(-400),
        end_date: daysFromNow(-300),
      })
      const activeRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(-30),
        end_date: daysFromNow(30),
      })
      const course = factories.courses.course({
        courseruns: [endedRun, activeRun],
      })
      const endedWithCertificate = factories.enrollment.courseEnrollment({
        run: {
          id: endedRun.id,
          start_date: endedRun.start_date,
          end_date: endedRun.end_date,
        },
        certificate: { uuid: "cert-123" },
        grades: [factories.enrollment.grade({ grade: 0.95 })],
      })
      const activeWithoutCertificate = factories.enrollment.courseEnrollment({
        run: {
          id: activeRun.id,
          start_date: activeRun.start_date,
          end_date: activeRun.end_date,
        },
        certificate: null,
        grades: [],
      })

      expect(
        selectBestEnrollment(course, [
          endedWithCertificate,
          activeWithoutCertificate,
        ]),
      ).toEqual(activeWithoutCertificate)
    })

    test("prefers the run in progress over an ended run with a higher grade", () => {
      const oldestRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(-570),
        end_date: daysFromNow(-70),
      })
      const olderRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(-210),
        end_date: daysFromNow(-80),
      })
      const activeRun = factories.courses.courseRun({
        id: 303,
        start_date: daysFromNow(-98),
        end_date: daysFromNow(1),
      })
      const course = factories.courses.course({
        courseruns: [oldestRun, olderRun, activeRun],
      })
      const enrollmentFor = (
        run: {
          id: number
          start_date?: string | null
          end_date?: string | null
        },
        grade: number,
      ) =>
        factories.enrollment.courseEnrollment({
          run: {
            id: run.id,
            start_date: run.start_date,
            end_date: run.end_date,
          },
          certificate: null,
          grades: [factories.enrollment.grade({ grade })],
        })
      const oldestEnrollment = enrollmentFor(oldestRun, 0.4)
      const olderEnrollment = enrollmentFor(olderRun, 0.12)
      const activeEnrollment = enrollmentFor(activeRun, 0.18)

      expect(
        selectBestEnrollment(course, [
          oldestEnrollment,
          olderEnrollment,
          activeEnrollment,
        ]),
      ).toEqual(activeEnrollment)
    })

    test("treats a run with no start date as underway rather than skipping it", () => {
      const undatedRun = factories.courses.courseRun({ id: 101 })
      const endedRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(-400),
        end_date: daysFromNow(-300),
      })
      const course = factories.courses.course({
        courseruns: [undatedRun, endedRun],
      })
      // An open enrollment with no dates on file; `getRunTimeState` calls this
      // underway, so selection has to agree or the card would show the ended
      // run and then label it "Ended".
      const undatedEnrollment = factories.enrollment.courseEnrollment({
        run: { id: undatedRun.id, start_date: null, end_date: null },
        certificate: null,
        grades: [],
      })
      const endedEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: endedRun.id,
          start_date: endedRun.start_date,
          end_date: endedRun.end_date,
        },
        certificate: null,
        grades: [],
      })

      expect(
        selectBestEnrollment(course, [undatedEnrollment, endedEnrollment]),
      ).toEqual(undatedEnrollment)
      expect(
        selectBestEnrollment(course, [endedEnrollment, undatedEnrollment]),
      ).toEqual(undatedEnrollment)
    })

    test("treats a run with no end date as still underway", () => {
      const openEndedRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(-30),
      })
      const endedRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(-20),
        end_date: daysFromNow(-1),
      })
      const course = factories.courses.course({
        courseruns: [openEndedRun, endedRun],
      })
      const openEndedEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: openEndedRun.id,
          start_date: openEndedRun.start_date,
          end_date: null,
        },
        certificate: null,
        grades: [],
      })
      const endedEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: endedRun.id,
          start_date: endedRun.start_date,
          end_date: endedRun.end_date,
        },
        certificate: null,
        grades: [],
      })

      // The ended run started more recently, so recency alone would pick it.
      expect(
        selectBestEnrollment(course, [openEndedEnrollment, endedEnrollment]),
      ).toEqual(openEndedEnrollment)
    })

    test("prefers the more recent run when every run has ended", () => {
      const olderRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(-800),
        end_date: daysFromNow(-700),
      })
      const newerRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(-400),
        end_date: daysFromNow(-300),
      })
      const course = factories.courses.course({
        courseruns: [olderRun, newerRun],
      })
      const olderEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: olderRun.id,
          start_date: olderRun.start_date,
          end_date: olderRun.end_date,
        },
        certificate: { uuid: "cert-1" },
        grades: [factories.enrollment.grade({ grade: 0.8 })],
      })
      const newerEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: newerRun.id,
          start_date: newerRun.start_date,
          end_date: newerRun.end_date,
        },
        certificate: { uuid: "cert-2" },
        grades: [factories.enrollment.grade({ grade: 0.8 })],
      })

      expect(
        selectBestEnrollment(course, [olderEnrollment, newerEnrollment]),
      ).toEqual(newerEnrollment)
      expect(
        selectBestEnrollment(course, [newerEnrollment, olderEnrollment]),
      ).toEqual(newerEnrollment)
    })

    test("keeps an older enrolled run when the course payload only lists the newer run", () => {
      const olderRun = factories.courses.courseRun({
        id: 101,
        title: "Older run",
      })
      const newerRun = factories.courses.courseRun({
        id: 202,
        title: "Newer run",
      })
      const course = factories.courses.course({
        id: 77,
        courseruns: [newerRun],
      })
      const olderEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: olderRun.id,
          title: olderRun.title,
          course: { id: course.id, title: course.title },
        },
        certificate: null,
        grades: [],
      })

      expect(selectBestEnrollment(course, [olderEnrollment])).toEqual(
        olderEnrollment,
      )
    })

    test("prefers the most recent run that has already started", () => {
      const olderRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(-800),
        end_date: daysFromNow(-700),
      })
      const newerRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(-400),
        end_date: daysFromNow(-300),
      })
      const course = factories.courses.course({
        courseruns: [olderRun, newerRun],
      })
      const olderEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: olderRun.id,
          start_date: olderRun.start_date,
          end_date: olderRun.end_date,
        },
        certificate: null,
        grades: [],
      })
      const newerEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: newerRun.id,
          start_date: newerRun.start_date,
          end_date: newerRun.end_date,
        },
        certificate: null,
        grades: [],
      })

      expect(
        selectBestEnrollment(course, [olderEnrollment, newerEnrollment]),
      ).toEqual(newerEnrollment)
      expect(
        selectBestEnrollment(course, [newerEnrollment, olderEnrollment]),
      ).toEqual(newerEnrollment)
    })

    test("does not pick an upcoming run over the current in-progress run", () => {
      const pastRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(-400),
        end_date: daysFromNow(-300),
      })
      const currentRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(-30),
        end_date: daysFromNow(30),
      })
      const upcomingRun = factories.courses.courseRun({
        id: 303,
        start_date: daysFromNow(60),
        end_date: daysFromNow(150),
      })
      const course = factories.courses.course({
        courseruns: [pastRun, currentRun, upcomingRun],
      })
      const pastEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: pastRun.id,
          start_date: pastRun.start_date,
          end_date: pastRun.end_date,
        },
        certificate: null,
        grades: [],
      })
      const currentEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: currentRun.id,
          start_date: currentRun.start_date,
          end_date: currentRun.end_date,
        },
        certificate: null,
        grades: [],
      })
      const upcomingEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: upcomingRun.id,
          start_date: upcomingRun.start_date,
          end_date: upcomingRun.end_date,
        },
        certificate: null,
        grades: [],
      })

      expect(
        selectBestEnrollment(course, [
          pastEnrollment,
          currentEnrollment,
          upcomingEnrollment,
        ]),
      ).toEqual(currentEnrollment)
    })

    test("prefers an upcoming run over an ended one", () => {
      const endedRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(-400),
        end_date: daysFromNow(-370),
      })
      const upcomingRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(150),
        end_date: daysFromNow(240),
      })
      const course = factories.courses.course({
        courseruns: [endedRun, upcomingRun],
      })
      const endedEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: endedRun.id,
          start_date: endedRun.start_date,
          end_date: endedRun.end_date,
        },
        certificate: null,
        grades: [],
      })
      const upcomingEnrollment = factories.enrollment.courseEnrollment({
        run: {
          id: upcomingRun.id,
          start_date: upcomingRun.start_date,
          end_date: upcomingRun.end_date,
        },
        certificate: null,
        grades: [],
      })

      expect(
        selectBestEnrollment(course, [endedEnrollment, upcomingEnrollment]),
      ).toEqual(upcomingEnrollment)
      expect(
        selectBestEnrollment(course, [upcomingEnrollment, endedEnrollment]),
      ).toEqual(upcomingEnrollment)
    })

    test("when every run is upcoming, prefers the soonest one", () => {
      const soonerRun = factories.courses.courseRun({
        id: 101,
        start_date: daysFromNow(10),
      })
      const laterRun = factories.courses.courseRun({
        id: 202,
        start_date: daysFromNow(100),
      })
      const course = factories.courses.course({
        courseruns: [soonerRun, laterRun],
      })
      const soonerEnrollment = factories.enrollment.courseEnrollment({
        run: { id: soonerRun.id, start_date: soonerRun.start_date },
        certificate: null,
        grades: [],
      })
      const laterEnrollment = factories.enrollment.courseEnrollment({
        run: { id: laterRun.id, start_date: laterRun.start_date },
        certificate: null,
        grades: [],
      })

      expect(
        selectBestEnrollment(course, [laterEnrollment, soonerEnrollment]),
      ).toEqual(soonerEnrollment)
    })
  })

  describe("groupCourseRunEnrollmentsByCourseId", () => {
    test("groups enrollments by their run's course id", () => {
      const enrollmentA1 = factories.enrollment.courseEnrollment({
        run: { course: { id: 1 } },
      })
      const enrollmentA2 = factories.enrollment.courseEnrollment({
        run: { course: { id: 1 } },
      })
      const enrollmentB = factories.enrollment.courseEnrollment({
        run: { course: { id: 2 } },
      })

      const grouped = groupCourseRunEnrollmentsByCourseId([
        enrollmentA1,
        enrollmentA2,
        enrollmentB,
      ])

      expect(grouped[1]).toEqual([enrollmentA1, enrollmentA2])
      expect(grouped[2]).toEqual([enrollmentB])
    })
  })

  describe("groupProgramEnrollmentsByProgramId", () => {
    test("creates a map keyed by program id", () => {
      const enrollment1 = factories.enrollment.programEnrollmentV3({
        program: factories.programs.program({ id: 101 }),
      })
      const enrollment2 = factories.enrollment.programEnrollmentV3({
        program: factories.programs.program({ id: 202 }),
      })

      const grouped = groupProgramEnrollmentsByProgramId([
        enrollment1,
        enrollment2,
      ])

      expect(grouped[101]).toEqual(enrollment1)
      expect(grouped[202]).toEqual(enrollment2)
    })
  })

  describe("isProgramAsCourse", () => {
    test("matches programs whose display_mode is Course", () => {
      const courseProgram = factories.programs.program({
        display_mode: DisplayModeEnum.Course,
      })
      const regularProgram = factories.programs.program({ display_mode: null })
      expect(isProgramAsCourse(courseProgram)).toBe(true)
      expect(isProgramAsCourse(regularProgram)).toBe(false)
    })
  })

  describe("isNonContractEnrollment", () => {
    test("matches enrollments with no b2b_contract_id", () => {
      const nonContract = factories.enrollment.courseEnrollment({
        b2b_contract_id: null,
      })
      const contract = factories.enrollment.courseEnrollment({
        b2b_contract_id: 42,
      })
      expect(isNonContractEnrollment(nonContract)).toBe(true)
      expect(isNonContractEnrollment(contract)).toBe(false)
    })
  })

  describe("enrollmentCourseIsInPrograms", () => {
    test("returns predicate matching enrollments whose course id appears in any program", () => {
      const programA = factories.programs.program({ courses: [10, 11] })
      const programB = factories.programs.program({ courses: [20] })
      const inA = factories.enrollment.courseEnrollment({
        run: { course: { id: 10 } },
      })
      const inB = factories.enrollment.courseEnrollment({
        run: { course: { id: 20 } },
      })
      const outside = factories.enrollment.courseEnrollment({
        run: { course: { id: 99 } },
      })

      const isCovered = enrollmentCourseIsInPrograms([programA, programB])
      expect([inA, inB, outside].filter(isCovered)).toEqual([inA, inB])
    })
  })

  describe("getNonContractProgramEnrollments", () => {
    test("excludes program enrollments whose program is in any contract", () => {
      const inContract = factories.enrollment.programEnrollmentV3({
        program: factories.programs.program({ id: 1 }),
      })
      const standalone = factories.enrollment.programEnrollmentV3({
        program: factories.programs.program({ id: 2 }),
      })
      const contracts = [factories.contracts.contract({ programs: [1] })]

      expect(
        getNonContractProgramEnrollments([inContract, standalone], contracts),
      ).toEqual([standalone])
    })
  })

  describe("excludeProgramsCompletedInContracts", () => {
    const contract = factories.contracts.contract({ id: 7 })
    const passed = [factories.enrollment.grade({ passed: true })]
    const courseEnrollment = (
      courseId: number,
      overrides: { b2b_contract_id: number | null; grades?: typeof passed },
    ) =>
      factories.enrollment.courseEnrollment({
        run: { course: { id: courseId } },
        grades: passed,
        ...overrides,
      })

    const setup = ({
      certificate = null,
      enrollmentMode = "audit",
    }: {
      certificate?: { uuid: string; link: string } | null
      enrollmentMode?: "audit" | "upgrade"
    } = {}) => {
      const reqTree = new factories.requirements.RequirementTreeBuilder()
      const required = reqTree.addOperator({ operator: "all_of" })
      required.addCourse({ course: 11 })
      required.addCourse({ course: 12 })
      const program = factories.programs.program({
        id: 1,
        courses: [11, 12],
        req_tree: reqTree.serialize(),
      })
      const programEnrollment = factories.enrollment.programEnrollmentV3({
        program: { id: program.id },
        enrollment_mode: enrollmentMode,
        certificate,
      })
      return { program, programEnrollment }
    }

    test.each([
      { label: "with no certificate", certificate: null },
      {
        label: "with a certificate",
        certificate: { uuid: "abc", link: "/certificate/program/abc/" },
      },
    ])(
      "drops a program completed only through a current contract, $label",
      ({ certificate }) => {
        const { program, programEnrollment } = setup({ certificate })
        const courseEnrollments = [11, 12].map((id) =>
          courseEnrollment(id, { b2b_contract_id: contract.id }),
        )
        expect(
          excludeProgramsCompletedInContracts(
            [programEnrollment],
            [program],
            courseEnrollments,
            [contract],
          ),
        ).toEqual([])
      },
    )

    test.each([
      {
        label: "the learner left the contract",
        contracts: [],
        enrollmentMode: "audit" as const,
        second: { b2b_contract_id: 7, grades: passed },
      },
      {
        label: "one course was taken outside the contract",
        contracts: [contract],
        enrollmentMode: "audit" as const,
        second: { b2b_contract_id: null, grades: passed },
      },
      {
        label: "the learner paid for the program",
        contracts: [contract],
        enrollmentMode: "upgrade" as const,
        second: { b2b_contract_id: 7, grades: passed },
      },
      {
        label: "the program isn't completed",
        contracts: [contract],
        enrollmentMode: "audit" as const,
        second: { b2b_contract_id: 7, grades: [] },
      },
    ])(
      "keeps a program when $label",
      ({ contracts, enrollmentMode, second }) => {
        const { program, programEnrollment } = setup({ enrollmentMode })
        expect(
          excludeProgramsCompletedInContracts(
            [programEnrollment],
            [program],
            [
              courseEnrollment(11, { b2b_contract_id: contract.id }),
              courseEnrollment(12, second),
            ],
            contracts,
          ),
        ).toEqual([programEnrollment])
      },
    )

    test("keeps a program with no course enrollments", () => {
      const { program, programEnrollment } = setup()
      expect(
        excludeProgramsCompletedInContracts(
          [programEnrollment],
          [program],
          [],
          [contract],
        ),
      ).toEqual([programEnrollment])
    })

    test("counts the courses of required programs", () => {
      const { program: child, programEnrollment: childEnrollment } = setup({
        certificate: { uuid: "abc", link: "/certificate/program/abc/" },
      })
      const reqTree = new factories.requirements.RequirementTreeBuilder()
      reqTree
        .addOperator({ operator: "all_of" })
        .addProgram({ program: child.id })
      const parent = factories.programs.program({
        id: 2,
        courses: [],
        req_tree: reqTree.serialize(),
      })
      const parentEnrollment = factories.enrollment.programEnrollmentV3({
        program: { id: parent.id },
        enrollment_mode: "audit",
        certificate: null,
      })
      const inContract = [11, 12].map((id) =>
        courseEnrollment(id, { b2b_contract_id: contract.id }),
      )
      const exclude = (enrollments: typeof inContract) =>
        excludeProgramsCompletedInContracts(
          [parentEnrollment, childEnrollment],
          [parent, child],
          enrollments,
          [contract],
        )

      expect(exclude(inContract)).toEqual([])
      expect(
        exclude([
          inContract[0],
          courseEnrollment(12, { b2b_contract_id: null }),
        ]),
      ).toEqual([parentEnrollment, childEnrollment])
    })
  })

  describe("getTopLevelProgramEnrollments", () => {
    test("excludes program enrollments whose program is a child in another program's req_tree", () => {
      const childProgram = factories.programs.program({ id: 50 })
      const parentProgram = factories.programs.program({
        id: 51,
        req_tree: [
          {
            id: 1,
            data: {
              node_type: "operator",
              operator: "all_of",
              operator_value: null,
              elective_flag: false,
              title: null,
              course: null,
              required_program: null,
            },
            children: [
              {
                id: 2,
                data: {
                  node_type: "program",
                  required_program: childProgram.id,
                  operator: null,
                  operator_value: null,
                  elective_flag: false,
                  title: null,
                  course: null,
                },
                children: [],
              },
            ],
          },
        ],
      })
      const childEnrollment = factories.enrollment.programEnrollmentV3({
        program: childProgram,
      })
      const parentEnrollment = factories.enrollment.programEnrollmentV3({
        program: parentProgram,
      })

      expect(
        getTopLevelProgramEnrollments(
          [childEnrollment, parentEnrollment],
          [parentProgram],
        ),
      ).toEqual([parentEnrollment])
    })
  })

  describe("getModuleCourseIdsFromPrograms", () => {
    test("returns the distinct set of course ids referenced anywhere in the programs' req_trees", () => {
      const program = factories.programs.program({
        req_tree: [
          {
            id: 1,
            data: {
              node_type: "operator",
              operator: "all_of",
              operator_value: null,
              elective_flag: false,
              title: null,
              course: null,
              required_program: null,
            },
            children: [
              {
                id: 2,
                data: {
                  node_type: "course",
                  course: 100,
                  operator: null,
                  operator_value: null,
                  elective_flag: false,
                  title: null,
                  required_program: null,
                },
                children: [],
              },
              {
                id: 3,
                data: {
                  node_type: "course",
                  course: 200,
                  operator: null,
                  operator_value: null,
                  elective_flag: false,
                  title: null,
                  required_program: null,
                },
                children: [],
              },
              {
                id: 4,
                data: {
                  node_type: "course",
                  course: 100,
                  operator: null,
                  operator_value: null,
                  elective_flag: false,
                  title: null,
                  required_program: null,
                },
                children: [],
              },
            ],
          },
        ],
      })

      expect(getModuleCourseIdsFromPrograms([program]).sort()).toEqual([
        100, 200,
      ])
    })

    test("dedupes course ids across multiple programs", () => {
      const makeCourseLeaf = (id: number, courseId: number) => ({
        id,
        data: {
          node_type: "course" as const,
          course: courseId,
          operator: null,
          operator_value: null,
          elective_flag: false,
          title: null,
          required_program: null,
        },
        children: [],
      })
      const makeProgram = (programId: number, courseIds: number[]) =>
        factories.programs.program({
          id: programId,
          req_tree: [
            {
              id: programId * 10,
              data: {
                node_type: "operator",
                operator: "all_of",
                operator_value: null,
                elective_flag: false,
                title: null,
                course: null,
                required_program: null,
              },
              children: courseIds.map((c) => makeCourseLeaf(c + programId, c)),
            },
          ],
        })

      const programA = makeProgram(1, [100, 200])
      const programB = makeProgram(2, [200, 300])

      expect(
        getModuleCourseIdsFromPrograms([programA, programB]).sort(),
      ).toEqual([100, 200, 300])
    })
  })

  describe("groupModuleCoursesByProgramId", () => {
    test("indexes courses by the program whose courses[] lists them", () => {
      const programA = factories.programs.program({ id: 1, courses: [10, 11] })
      const programB = factories.programs.program({ id: 2, courses: [20] })
      const course10 = factories.courses.course({ id: 10 })
      const course11 = factories.courses.course({ id: 11 })
      const course20 = factories.courses.course({ id: 20 })
      const courseUnreferenced = factories.courses.course({ id: 99 })

      const grouped = groupModuleCoursesByProgramId(
        [programA, programB],
        [course10, course11, course20, courseUnreferenced],
      )

      expect(grouped[1]).toEqual([course10, course11])
      expect(grouped[2]).toEqual([course20])
    })

    test("maps program with empty courses[] to an empty array", () => {
      const program = factories.programs.program({ id: 1, courses: [] })
      const course = factories.courses.course({ id: 10 })
      expect(groupModuleCoursesByProgramId([program], [course])).toEqual({
        1: [],
      })
    })
  })

  describe("bucketAndSortHomeEnrollments", () => {
    const past = new Date(Date.now() - 1000 * 60 * 60 * 24).toISOString()
    const future = new Date(Date.now() + 1000 * 60 * 60 * 24).toISOString()

    test("buckets enrollments by status and sorts each bucket", () => {
      const completedEnrollment = factories.enrollment.courseEnrollment({
        grades: [factories.enrollment.grade({ grade: 0.9, passed: true })],
        run: { course: { title: "Zeta" } },
      })
      const expiredEnrollment = factories.enrollment.courseEnrollment({
        run: { start_date: past, end_date: past, course: { title: "Alpha" } },
      })
      const startedAlpha = factories.enrollment.courseEnrollment({
        run: { start_date: past, end_date: future, course: { title: "Alpha" } },
      })
      const startedBeta = factories.enrollment.courseEnrollment({
        run: { start_date: past, end_date: future, course: { title: "Beta" } },
      })
      const notStartedSooner = factories.enrollment.courseEnrollment({
        run: {
          start_date: future,
          end_date: null,
          course: { title: "Late" },
        },
      })
      const notStartedLater = factories.enrollment.courseEnrollment({
        run: {
          start_date: new Date(
            Date.now() + 1000 * 60 * 60 * 24 * 7,
          ).toISOString(),
          end_date: null,
          course: { title: "Earlier-by-title-but-later-by-date" },
        },
      })

      const buckets = bucketAndSortHomeEnrollments([
        notStartedLater,
        startedBeta,
        startedAlpha,
        notStartedSooner,
        expiredEnrollment,
        completedEnrollment,
      ])

      expect(buckets.completed).toEqual([completedEnrollment])
      expect(buckets.expired).toEqual([expiredEnrollment])
      expect(buckets.started).toEqual([startedAlpha, startedBeta])
      expect(buckets.notStarted).toEqual([notStartedSooner, notStartedLater])
    })

    test("classifies a completed enrollment whose end_date has passed as completed, not expired", () => {
      const completedAndExpired = factories.enrollment.courseEnrollment({
        grades: [factories.enrollment.grade({ grade: 0.9, passed: true })],
        run: { start_date: past, end_date: past },
      })

      const buckets = bucketAndSortHomeEnrollments([completedAndExpired])

      expect(buckets.completed).toEqual([completedAndExpired])
      expect(buckets.expired).toEqual([])
    })
  })

  describe("assembleHomeCardList", () => {
    test("orders cards started → notStarted → completed → programEnrollments → expired with type tags", () => {
      const started = factories.enrollment.courseEnrollment()
      const notStarted = factories.enrollment.courseEnrollment()
      const completed = factories.enrollment.courseEnrollment()
      const expired = factories.enrollment.courseEnrollment()
      const programEnrollment = factories.enrollment.programEnrollmentV3()

      const { cards } = assembleHomeCardList({
        started: [started],
        notStarted: [notStarted],
        completed: [completed],
        expired: [expired],
        programEnrollments: [programEnrollment],
      })

      expect(cards).toEqual([
        { type: "courserun-enrollment", data: started },
        { type: "courserun-enrollment", data: notStarted },
        { type: "courserun-enrollment", data: completed },
        { type: "program-enrollment", data: programEnrollment },
        { type: "courserun-enrollment", data: expired },
      ])
    })

    test("initiallyVisibleCount is the non-expired count when any non-expired exist (all expired hidden)", () => {
      const { initiallyVisibleCount, cards } = assembleHomeCardList({
        started: [factories.enrollment.courseEnrollment()],
        notStarted: [],
        completed: [factories.enrollment.courseEnrollment()],
        expired: [
          factories.enrollment.courseEnrollment(),
          factories.enrollment.courseEnrollment(),
        ],
        programEnrollments: [factories.enrollment.programEnrollmentV3()],
      })

      // 1 started + 1 completed + 1 program enrollment visible; 2 expired hidden
      expect(initiallyVisibleCount).toBe(3)
      expect(cards).toHaveLength(5)
    })

    test("promotes up to MIN_VISIBLE expired when there are no non-expired cards", () => {
      const expired = Array.from({ length: 5 }, () =>
        factories.enrollment.courseEnrollment(),
      )

      const { initiallyVisibleCount } = assembleHomeCardList({
        started: [],
        notStarted: [],
        completed: [],
        expired,
        programEnrollments: [],
      })

      expect(initiallyVisibleCount).toBe(3)
    })

    test("shows all expired when there are no non-expired cards and fewer than MIN_VISIBLE expired", () => {
      const { initiallyVisibleCount } = assembleHomeCardList({
        started: [],
        notStarted: [],
        completed: [],
        expired: [
          factories.enrollment.courseEnrollment(),
          factories.enrollment.courseEnrollment(),
        ],
        programEnrollments: [],
      })

      expect(initiallyVisibleCount).toBe(2)
    })

    test("makes every card visible when there are no expired cards", () => {
      const { cards, initiallyVisibleCount } = assembleHomeCardList({
        started: [factories.enrollment.courseEnrollment()],
        notStarted: [],
        completed: [factories.enrollment.courseEnrollment()],
        expired: [],
        programEnrollments: [factories.enrollment.programEnrollmentV3()],
      })

      expect(initiallyVisibleCount).toBe(cards.length)
      expect(cards).toHaveLength(3)
    })

    test("empty input yields no cards and zero visible", () => {
      expect(
        assembleHomeCardList({
          started: [],
          notStarted: [],
          completed: [],
          expired: [],
          programEnrollments: [],
        }),
      ).toEqual({ cards: [], initiallyVisibleCount: 0 })
    })
  })

  describe("contract dashboard helpers", () => {
    test("programHasContractRuns checks course membership in contract course ids", () => {
      const program = factories.programs.program({ courses: [10, 20] })
      const contractCourseIds = new Set([20, 99])

      expect(programHasContractRuns(program, contractCourseIds)).toBe(true)
      expect(programHasContractRuns(program, new Set([99]))).toBe(false)
    })

    test("getSortedStandaloneContractPrograms excludes collection programs and sorts by contract order", () => {
      const programA = factories.programs.program({ id: 1, courses: [101] })
      const programB = factories.programs.program({ id: 2, courses: [102] })
      const programC = factories.programs.program({ id: 3, courses: [103] })
      const contract = factories.contracts.contract({
        programs: [3, 1, 2],
      })
      const collection = factories.programs.programCollection({
        programs: [{ id: 2, title: programB.title, order: 1 }],
      })
      const contractCourses = [
        factories.courses.course({ id: 101 }),
        factories.courses.course({ id: 103 }),
      ]

      const programs = getSortedStandaloneContractPrograms(
        [programA, programB, programC],
        [collection],
        contract,
        contractCourses,
      )

      expect(programs.map((program) => program.id)).toEqual([3, 1])
    })

    test("getSortedStandaloneContractPrograms returns empty when contract has no programs", () => {
      const program = factories.programs.program({ id: 1, courses: [101] })
      const contract = factories.contracts.contract({ programs: [] })

      const programs = getSortedStandaloneContractPrograms(
        [program],
        [],
        contract,
        [factories.courses.course({ id: 101 })],
      )

      expect(programs).toEqual([])
    })

    test("getSortedStandaloneContractPrograms filters by contract course availability", () => {
      const programWithContracts = factories.programs.program({
        id: 1,
        courses: [101, 102],
      })
      const programNoContracts = factories.programs.program({
        id: 2,
        courses: [201, 202],
      })
      const contract = factories.contracts.contract({
        programs: [1, 2],
      })
      const contractCourses = [
        factories.courses.course({ id: 101 }),
        factories.courses.course({ id: 102 }),
      ]

      const programs = getSortedStandaloneContractPrograms(
        [programWithContracts, programNoContracts],
        [],
        contract,
        contractCourses,
      )

      expect(programs.map((p) => p.id)).toEqual([1])
    })

    test("getSortedStandaloneContractPrograms preserves contract-specified sort order", () => {
      const programs = [
        factories.programs.program({ id: 10, courses: [1001] }),
        factories.programs.program({ id: 20, courses: [2001] }),
        factories.programs.program({ id: 30, courses: [3001] }),
      ]
      const contract = factories.contracts.contract({
        programs: [30, 10, 20],
      })
      const contractCourses = [
        factories.courses.course({ id: 1001 }),
        factories.courses.course({ id: 2001 }),
        factories.courses.course({ id: 3001 }),
      ]

      const result = getSortedStandaloneContractPrograms(
        programs,
        [],
        contract,
        contractCourses,
      )

      expect(result.map((p) => p.id)).toEqual([30, 10, 20])
    })

    test("getSortedStandaloneContractPrograms returns empty when all programs are filtered", () => {
      const programInCollection = factories.programs.program({
        id: 1,
        courses: [101],
      })
      const programNoContractRuns = factories.programs.program({
        id: 2,
        courses: [201, 202],
      })
      const contract = factories.contracts.contract({
        programs: [1, 2],
      })
      const collection = factories.programs.programCollection({
        programs: [{ id: 1, title: programInCollection.title, order: 1 }],
      })
      // Contract only has courses 101, so program 2 (courses 201, 202) has no contract runs
      const contractCourses = [factories.courses.course({ id: 101 })]

      const programs = getSortedStandaloneContractPrograms(
        [programInCollection, programNoContractRuns],
        [collection],
        contract,
        contractCourses,
      )

      expect(programs).toEqual([])
    })

    test("getRenderableContractCollections keeps only collections with in-contract programs that have contract runs", () => {
      const programA = factories.programs.program({ id: 10, courses: [1001] })
      const programB = factories.programs.program({ id: 20, courses: [2001] })
      const programC = factories.programs.program({ id: 30, courses: [3001] })
      const contract = factories.contracts.contract({ programs: [10, 20] })

      const noValidRuns = factories.programs.programCollection({
        id: 1,
        programs: [{ id: 10, title: programA.title, order: 1 }],
      })
      const validRuns = factories.programs.programCollection({
        id: 2,
        programs: [{ id: 20, title: programB.title, order: 1 }],
      })
      const outsideContract = factories.programs.programCollection({
        id: 3,
        programs: [{ id: 30, title: programC.title, order: 1 }],
      })

      expect(
        getRenderableContractCollections(
          [noValidRuns, validRuns, outsideContract],
          [programA, programB, programC],
          contract,
          [factories.courses.course({ id: 2001 })],
        ).map((collection) => collection.id),
      ).toEqual([2])
    })

    test("getProgramCoursesInContractOrder preserves program course id order and skips missing", () => {
      const program = factories.programs.program({ courses: [3, 1, 2] })
      const course1 = factories.courses.course({ id: 1 })
      const course2 = factories.courses.course({ id: 2 })

      const courses = getProgramCoursesInContractOrder(program, [
        course2,
        course1,
      ])

      expect(courses.map((course) => course.id)).toEqual([1, 2])
    })

    test("getCollectionFirstCoursesInDisplayOrder follows collection order and selects first available contract course", () => {
      const programA = factories.programs.program({
        id: 10,
        courses: [101, 102],
      })
      const programB = factories.programs.program({ id: 20, courses: [201] })
      const collection = factories.programs.programCollection({
        programs: [
          { id: 10, title: programA.title, order: 2 },
          { id: 20, title: programB.title, order: 1 },
        ],
      })
      const course102 = factories.courses.course({ id: 102 })
      const course201 = factories.courses.course({ id: 201 })

      const courses = getCollectionFirstCoursesInDisplayOrder(
        collection,
        [programA, programB],
        [course102, course201],
      )

      expect(courses.map((course) => course.id)).toEqual([201, 102])
    })
  })

  describe("buildCourseEntry", () => {
    test("returns null displayedEnrollment and a displayedRun when there are no enrollments", () => {
      const run = factories.courses.courseRun({ id: 100 })
      const course = factories.courses.course({
        courseruns: [run],
        next_run_id: run.id,
      })
      const entry = buildCourseEntry(course, [], {})!

      expect(entry.displayedEnrollment).toBeNull()
      expect(entry.displayedRun).not.toBeNull()
      expect(entry.displayedRun?.id).toBe(run.id)
    })

    test("returns correct displayedEnrollment for single enrollment", () => {
      const run = factories.courses.courseRun({ id: 201 })
      const course = factories.courses.course({
        courseruns: [run],
        next_run_id: run.id,
      })
      const enrollment = factories.enrollment.courseEnrollment({
        run: {
          ...run,
          language: LanguageEnum.En,
          course: { id: course.id, title: course.title },
        },
      })

      const entry = buildCourseEntry(course, [enrollment], {})!

      expect(entry.displayedEnrollment).toBe(enrollment)
      expect(entry.displayedRun?.id).toBe(run.id)
    })

    test("without selected language picks the in-progress run via the legacy path", () => {
      const run = factories.courses.courseRun({ id: 301 })
      const course = factories.courses.course({ courseruns: [run] })
      const ended = factories.enrollment.courseEnrollment({
        run: {
          id: run.id,
          start_date: daysFromNow(-400),
          end_date: daysFromNow(-300),
        },
        certificate: { uuid: "cert-abc" },
        grades: [factories.enrollment.grade({ grade: 0.9, passed: true })],
      })
      const inProgress = factories.enrollment.courseEnrollment({
        run: {
          id: run.id,
          start_date: daysFromNow(-30),
          end_date: daysFromNow(30),
        },
        certificate: null,
        grades: [factories.enrollment.grade({ grade: 0.5, passed: false })],
      })

      // no selectedLanguageKey → legacy path
      const entry = buildCourseEntry(course, [ended, inProgress], {})!

      expect(entry.displayedEnrollment).toBe(inProgress)
    })

    test("contract-scoped: does not pick an enrollment from a different contract", () => {
      const run = factories.courses.courseRun({
        id: 501,
        b2b_contract: 10,
        courseware_id: "cw-501",
        courseware_url: "https://example.com/501",
        is_enrollable: true,
      })
      const course = factories.courses.course({
        courseruns: [run],
        next_run_id: run.id,
      })
      // enrollment belongs to contract 99, not contract 10
      const otherContractEnrollment = factories.enrollment.courseEnrollment({
        b2b_contract_id: 99,
        run: {
          ...run,
          language: LanguageEnum.En,
          course: { id: course.id, title: course.title },
        },
      })

      const entry = buildCourseEntry(course, [otherContractEnrollment], {
        contractId: 10,
      })!

      expect(entry.displayedEnrollment).toBeNull()
    })

    test("contract-scoped: picks the matching-contract enrollment when multiple are present", () => {
      const run = factories.courses.courseRun({
        id: 501,
        b2b_contract: 1,
        courseware_id: "cw-501",
        is_enrollable: true,
      })
      const course = factories.courses.course({
        courseruns: [run],
        next_run_id: run.id,
      })
      const otherContractEnrollment = factories.enrollment.courseEnrollment({
        b2b_contract_id: 2,
        run: { ...run, course: { id: course.id, title: course.title } },
      })
      const selectedContractEnrollment = factories.enrollment.courseEnrollment({
        b2b_contract_id: 1,
        run: { ...run, course: { id: course.id, title: course.title } },
      })

      const entry = buildCourseEntry(
        course,
        [otherContractEnrollment, selectedContractEnrollment],
        {
          contractId: 1,
        },
      )!

      expect(entry.displayedEnrollment?.b2b_contract_id).toBe(1)
    })

    test("stores all input enrollments uncollapsed regardless of displayedEnrollment choice", () => {
      const run = factories.courses.courseRun({ id: 601 })
      const course = factories.courses.course({ courseruns: [run] })
      const e1 = factories.enrollment.courseEnrollment({
        run: {
          id: run.id,
          start_date: daysFromNow(-400),
          end_date: daysFromNow(-300),
        },
        certificate: null,
      })
      const e2 = factories.enrollment.courseEnrollment({
        run: {
          id: run.id,
          start_date: daysFromNow(-30),
          end_date: daysFromNow(30),
        },
        certificate: null,
      })

      const entry = buildCourseEntry(course, [e1, e2], {})!

      // displayedEnrollment picks the run in progress (e2), but all remain on entry
      expect(entry.enrollments).toEqual([e1, e2])
      expect(entry.displayedEnrollment).toBe(e2)
    })

    test("passthrough: course, contractId, and ancestorContext are stored verbatim", () => {
      const run = factories.courses.courseRun({ id: 701 })
      const course = factories.courses.course({ courseruns: [run] })
      const programEnrollment = factories.enrollment.programEnrollmentV3()
      const ancestorContext = { programEnrollment }

      const entry = buildCourseEntry(course, [], {
        contractId: 42,
        ancestorContext,
      })!

      expect(entry.course).toBe(course)
      expect(entry.contractId).toBe(42)
      expect(entry.ancestorContext).toBe(ancestorContext)
    })

    test("isContractPageResource is stored verbatim", () => {
      const course = factories.courses.course()

      const entry = buildCourseEntry(course, [], {
        isContractPageResource: true,
      })!

      expect(entry.isContractPageResource).toBe(true)
    })
  })

  describe("buildRequirementSections", () => {
    /**
     * Builds a flat req_tree with one all_of section containing the given course ids.
     * Convenience helper for tests that only need one section.
     */
    const makeSingleSectionReqTree = (courseIds: number[]) => {
      const root = new RequirementTreeBuilder()
      const op = root.addOperator({ operator: "all_of", title: "Core Courses" })
      courseIds.forEach((id) => op.addCourse({ course: id }))
      return root.serialize()
    }

    test("produces a course arm item for each course found in programCourses", () => {
      const course = factories.courses.course({ id: 1001 })
      const reqTree = makeSingleSectionReqTree([course.id])

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [course],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections).toHaveLength(1)
      expect(sections[0].items).toHaveLength(1)
      expect(sections[0].items[0].kind).toBe("course")
      if (sections[0].items[0].kind === "course") {
        expect(sections[0].items[0].entry.course).toBe(course)
      }
    })

    test("drops a course item when course id is not in programCourses", () => {
      const reqTree = makeSingleSectionReqTree([9999])

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [], // 9999 not present
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })

      // Section has no items → filtered out
      expect(sections).toHaveLength(0)
    })

    test("produces a program-as-course arm for programs with display_mode Course", () => {
      const moduleCourse = factories.courses.course({ id: 2001 })
      const requiredProgram = factories.programs.program({
        id: 3001,
        display_mode: DisplayModeEnum.Course,
        courses: [moduleCourse.id],
      })
      const programEnrollment = factories.enrollment.programEnrollmentV3({
        program: factories.programs.simpleProgram({ id: requiredProgram.id }),
      })
      const programEnrollmentsById = {
        [requiredProgram.id]: programEnrollment,
      }
      const root = new RequirementTreeBuilder()
      const op = root.addOperator({ operator: "all_of", title: "Modules" })
      op.addProgram({ program: requiredProgram.id })
      const reqTree = root.serialize()

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [],
        enrollmentsByCourseId: {},
        programEnrollmentsById,
        requiredPrograms: [requiredProgram],
        requiredProgramModuleCoursesByProgramId: {
          [requiredProgram.id]: [moduleCourse],
        },
      })

      expect(sections).toHaveLength(1)
      expect(sections[0].items[0].kind).toBe("program-as-course")
      if (sections[0].items[0].kind === "program-as-course") {
        expect(sections[0].items[0].courseProgram).toBe(requiredProgram)
        expect(sections[0].items[0].moduleCourses).toEqual([moduleCourse])
        expect(sections[0].items[0].courseProgramEnrollment).toBe(
          programEnrollment,
        )
      }
    })

    test("produces a program arm for regular programs, carrying the enrollment when one exists", () => {
      const requiredProgram = factories.programs.program({
        id: 4001,
        display_mode: null,
      })
      const programEnrollment = factories.enrollment.programEnrollmentV3({
        program: factories.programs.simpleProgram({ id: requiredProgram.id }),
      })
      const root = new RequirementTreeBuilder()
      const op = root.addOperator({ operator: "all_of", title: "Programs" })
      op.addProgram({ program: requiredProgram.id })
      const reqTree = root.serialize()

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [],
        enrollmentsByCourseId: {},
        programEnrollmentsById: { [requiredProgram.id]: programEnrollment },
        requiredPrograms: [requiredProgram],
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections).toHaveLength(1)
      expect(sections[0].items[0].kind).toBe("program")
      if (sections[0].items[0].kind === "program") {
        expect(sections[0].items[0].program).toBe(requiredProgram)
        expect(sections[0].items[0].programEnrollment).toBe(programEnrollment)
      }
    })

    test("produces a program arm even when there is no enrollment for it (unenrolled nested programs still render)", () => {
      const requiredProgram = factories.programs.program({
        id: 5001,
        display_mode: null,
      })
      const root = new RequirementTreeBuilder()
      const op = root.addOperator({ operator: "all_of", title: "Programs" })
      op.addProgram({ program: requiredProgram.id })
      const reqTree = root.serialize()

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {}, // no enrollment for this program
        requiredPrograms: [requiredProgram],
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections).toHaveLength(1)
      expect(sections[0].items[0].kind).toBe("program")
      if (sections[0].items[0].kind === "program") {
        expect(sections[0].items[0].program).toBe(requiredProgram)
        expect(sections[0].items[0].programEnrollment).toBeUndefined()
      }
    })

    test("program arm's moduleCourses resolve from requiredProgramModuleCoursesByProgramId", () => {
      const childCourse = factories.courses.course({ id: 5101 })
      const requiredProgram = factories.programs.program({
        id: 5201,
        display_mode: null,
        courses: [childCourse.id],
      })
      const root = new RequirementTreeBuilder()
      const op = root.addOperator({ operator: "all_of", title: "Tracks" })
      op.addProgram({ program: requiredProgram.id })

      const { sections } = buildRequirementSections({
        reqTree: root.serialize(),
        programCourses: [],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [requiredProgram],
        requiredProgramModuleCoursesByProgramId: {
          [requiredProgram.id]: [childCourse],
        },
      })

      expect(sections).toHaveLength(1)
      const item = sections[0].items[0]
      expect(item.kind).toBe("program")
      if (item.kind === "program") {
        expect(item.moduleCourses).toEqual([childCourse])
      }
    })

    test("drops a program item when the program id is not in requiredPrograms", () => {
      const root = new RequirementTreeBuilder()
      const op = root.addOperator({ operator: "all_of", title: "Programs" })
      op.addProgram({ program: 9999 })
      const reqTree = root.serialize()

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [], // 9999 not present
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections).toHaveLength(0)
    })

    test("filters out sections with no items", () => {
      const root = new RequirementTreeBuilder()
      // Section A — will have an item
      const opA = root.addOperator({ operator: "all_of", title: "Section A" })
      const courseA = factories.courses.course({ id: 6001 })
      opA.addCourse({ course: courseA.id })
      // Section B — course not in programCourses → no items
      const opB = root.addOperator({ operator: "all_of", title: "Section B" })
      opB.addCourse({ course: 9999 })
      const reqTree = root.serialize()

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [courseA],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections).toHaveLength(1)
      expect(sections[0].title).toBe("Section A")
    })

    test("preserves req_tree ordering across sections", () => {
      const c1 = factories.courses.course({ id: 7001 })
      const c2 = factories.courses.course({ id: 7002 })
      const c3 = factories.courses.course({ id: 7003 })
      const root = new RequirementTreeBuilder()
      const op1 = root.addOperator({ operator: "all_of", title: "First" })
      op1.addCourse({ course: c1.id })
      const op2 = root.addOperator({ operator: "all_of", title: "Second" })
      op2.addCourse({ course: c2.id })
      const op3 = root.addOperator({ operator: "all_of", title: "Third" })
      op3.addCourse({ course: c3.id })
      const reqTree = root.serialize()

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [c1, c2, c3],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections.map((s) => s.title)).toEqual(["First", "Second", "Third"])
    })

    test("per-section completed/total: one passing enrollment → completed=1, total=1", () => {
      const course = factories.courses.course({ id: 8001 })
      const root = new RequirementTreeBuilder()
      const op = root.addOperator({ operator: "all_of", title: "Core" })
      op.addCourse({ course: course.id })
      const reqTree = root.serialize()

      const enrollment = factories.enrollment.courseEnrollment({
        run: { course: { id: course.id } },
        grades: [factories.enrollment.grade({ passed: true })],
      })

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [course],
        enrollmentsByCourseId: { [course.id]: [enrollment] },
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections[0].completed).toBe(1)
      expect(sections[0].total).toBe(1)
    })

    test("overall counts are computed over POST-filter sections only (ghost dropped section does not inflate counts)", () => {
      // keptCourse appears in programCourses → its section survives the filter.
      // ghostCourseId is absent from programCourses → its section is dropped.
      // The ghost enrollment has a passing grade, so a buggy pre-filter
      // implementation (counting over ALL parsed sections before the
      // `items.length > 0` filter) would report completedCount=1 and totalCount=2
      // instead of the correct completedCount=0 and totalCount=1.
      const keptCourse = factories.courses.course({ id: 9001 })
      const ghostCourseId = 9999

      const root = new RequirementTreeBuilder()
      const opKept = root.addOperator({ operator: "all_of", title: "Kept" })
      opKept.addCourse({ course: keptCourse.id })
      const opDropped = root.addOperator({
        operator: "all_of",
        title: "Dropped",
      })
      opDropped.addCourse({ course: ghostCourseId })
      const reqTree = root.serialize()

      const ghostEnrollment = factories.enrollment.courseEnrollment({
        run: { course: { id: ghostCourseId } },
        grades: [factories.enrollment.grade({ passed: true })],
      })

      const result = buildRequirementSections({
        reqTree,
        // keptCourse is present; ghostCourseId is intentionally absent →
        // the "Dropped" section will have no items and be filtered out.
        programCourses: [keptCourse],
        enrollmentsByCourseId: { [ghostCourseId]: [ghostEnrollment] },
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })

      // Only the "Kept" section survives; the ghost section is dropped.
      expect(result.sections).toHaveLength(1)
      expect(result.sections[0].title).toBe("Kept")
      // totalCount = 1 (only the kept course); completedCount = 0 (no enrollment for keptCourse).
      // A buggy pre-filter implementation would return totalCount=2, completedCount=1.
      expect(result.totalCount).toBe(1)
      expect(result.completedCount).toBe(0)
    })

    describe("getRequirementSectionTitle behavior", () => {
      test("uses node.data.title when present", () => {
        const c = factories.courses.course({ id: 10001 })
        const root = new RequirementTreeBuilder()
        const op = root.addOperator({
          operator: "all_of",
          title: "Custom Section Title",
        })
        op.addCourse({ course: c.id })
        const reqTree = root.serialize()

        const { sections } = buildRequirementSections({
          reqTree,
          programCourses: [c],
          enrollmentsByCourseId: {},
          programEnrollmentsById: {},
          requiredPrograms: [],
          requiredProgramModuleCoursesByProgramId: {},
        })

        expect(sections[0].title).toBe("Custom Section Title")
      })

      test("returns 'Electives (Complete N)' for min_number_of elective with operator_value", () => {
        const c = factories.courses.course({ id: 10002 })
        const root = new RequirementTreeBuilder()
        // RequirementTreeBuilder sets elective_flag=true for min_number_of operators
        const op = root.addOperator({
          operator: "min_number_of",
          operator_value: "3",
        })
        op.addCourse({ course: c.id })
        const reqTree = root.serialize()
        // Manually clear the auto-set title so that the title fallback logic kicks in
        reqTree[0].data.title = null

        const { sections } = buildRequirementSections({
          reqTree,
          programCourses: [c],
          enrollmentsByCourseId: {},
          programEnrollmentsById: {},
          requiredPrograms: [],
          requiredProgramModuleCoursesByProgramId: {},
        })

        expect(sections[0].title).toBe("Electives (Complete 3)")
      })

      test("returns 'Elective Courses' for elective without operator_value", () => {
        const c = factories.courses.course({ id: 10003 })
        // Build node manually to control all data fields precisely
        const opNode = {
          id: 55555,
          data: {
            node_type: "operator" as const,
            operator: "all_of" as const,
            operator_value: null,
            elective_flag: true,
            title: null,
            course: null,
            required_program: null,
          },
          children: [
            {
              id: 55556,
              data: {
                node_type: "course" as const,
                course: c.id,
                operator: null,
                operator_value: null,
                elective_flag: false,
                title: null,
                required_program: null,
              },
              children: [],
            },
          ],
        }

        const { sections } = buildRequirementSections({
          reqTree: [opNode],
          programCourses: [c],
          enrollmentsByCourseId: {},
          programEnrollmentsById: {},
          requiredPrograms: [],
          requiredProgramModuleCoursesByProgramId: {},
        })

        expect(sections[0].title).toBe("Elective Courses")
      })

      test("returns 'Core Courses' when no title and not elective", () => {
        const c = factories.courses.course({ id: 10004 })
        const opNode = {
          id: 66666,
          data: {
            node_type: "operator" as const,
            operator: "all_of" as const,
            operator_value: null,
            elective_flag: false,
            title: null,
            course: null,
            required_program: null,
          },
          children: [
            {
              id: 66667,
              data: {
                node_type: "course" as const,
                course: c.id,
                operator: null,
                operator_value: null,
                elective_flag: false,
                title: null,
                required_program: null,
              },
              children: [],
            },
          ],
        }

        const { sections } = buildRequirementSections({
          reqTree: [opNode],
          programCourses: [c],
          enrollmentsByCourseId: {},
          programEnrollmentsById: {},
          requiredPrograms: [],
          requiredProgramModuleCoursesByProgramId: {},
        })

        expect(sections[0].title).toBe("Core Courses")
      })
    })

    test("course arm entry carries ancestorContext from ancestorProgramEnrollment", () => {
      const course = factories.courses.course({ id: 11001 })
      const reqTree = makeSingleSectionReqTree([course.id])
      const programEnrollment = factories.enrollment.programEnrollmentV3()

      const { sections } = buildRequirementSections({
        reqTree,
        programCourses: [course],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
        ancestorProgramEnrollment: programEnrollment,
      })

      const item = sections[0].items[0]
      expect(item.kind).toBe("course")
      if (item.kind === "course") {
        expect(item.entry.ancestorContext?.programEnrollment).toBe(
          programEnrollment,
        )
      }
    })

    test("section key equals node id", () => {
      const c = factories.courses.course({ id: 12001 })
      const opNode = {
        id: 77777,
        data: {
          node_type: "operator" as const,
          operator: "all_of" as const,
          operator_value: null,
          elective_flag: false,
          title: "Keyed Section",
          course: null,
          required_program: null,
        },
        children: [
          {
            id: 77778,
            data: {
              node_type: "course" as const,
              course: c.id,
              operator: null,
              operator_value: null,
              elective_flag: false,
              title: null,
              required_program: null,
            },
            children: [],
          },
        ],
      }

      const { sections } = buildRequirementSections({
        reqTree: [opNode],
        programCourses: [c],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })

      expect(sections[0].key).toBe(opNode.id)
    })
  })

  describe("buildRequirementSections with program tracks", () => {
    const withCourses = (
      operator: RequirementTreeBuilder,
      courseIds: number[],
    ) => {
      courseIds.forEach((course) => operator.addCourse({ course }))
      return operator
    }

    /**
     * Core (all_of 101, 102), a tracks container with "General" (all_of 201,
     * 202) and "Methods" (all_of 201, 203), then a capstone (all_of 301).
     */
    const setup = () => {
      const root = new RequirementTreeBuilder()
      withCourses(
        root.addOperator({ operator: "all_of", title: "Core Courses" }),
        [101, 102],
      )
      const container = root.addOperator({
        operator: "min_number_of",
        operator_value: "1",
        title: "Tracks",
      })
      const general = container.addTrack({ title: "General" })
      withCourses(general.addOperator({ operator: "all_of" }), [201, 202])
      const methods = container.addTrack({ title: "Methods" })
      withCourses(methods.addOperator({ operator: "all_of" }), [201, 203])
      withCourses(
        root.addOperator({ operator: "all_of", title: "Capstone" }),
        [301],
      )
      const programCourses = [101, 102, 201, 202, 203, 301].map((id) =>
        factories.courses.course({ id }),
      )
      return { reqTree: root.serialize(), programCourses, general, methods }
    }

    const passed = (courseId: number) => [
      factories.enrollment.courseEnrollment({
        run: { course: { id: courseId } },
        grades: [factories.enrollment.grade({ passed: true })],
      }),
    ]

    const build = (
      opts: {
        track?: "General" | "Methods" | "missing"
        passedCourseIds?: number[]
      } = {},
    ) => {
      const { reqTree, programCourses, general, methods } = setup()
      const trackId = {
        General: general.id,
        Methods: methods.id,
        missing: 999999,
      }[opts.track ?? "missing"]
      const enrollmentsByCourseId = Object.fromEntries(
        (opts.passedCourseIds ?? []).map((id) => [id, passed(id)]),
      )
      const result = buildRequirementSections({
        reqTree,
        programCourses,
        enrollmentsByCourseId,
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
        ancestorProgramEnrollment: factories.enrollment.programEnrollmentV3({
          track: opts.track ? { id: trackId, title: opts.track } : null,
        }),
      })
      return { ...result, programCourses, general, methods }
    }

    const sectionCourseIds = (sections: RequirementSection[]) =>
      sections.map((section) =>
        section.items.map((item) =>
          item.kind === "course" ? item.entry.course.id : null,
        ),
      )

    test("shows a track placeholder between the core and the capstone until a track is chosen", () => {
      const { sections, completedCount, totalCount, trackState } = build({
        passedCourseIds: [101],
      })
      expect(
        sections.map((s) => [s.title, s.trackAction, s.items.length]),
      ).toEqual([
        ["Core Courses", undefined, 2],
        ["Track courses", "choose", 0],
        ["Capstone", undefined, 1],
      ])
      // The total of 0 hides the placeholder's count.
      expect([sections[1].completed, sections[1].total]).toEqual([0, 0])
      // Core (1 of 2) + Capstone (0 of 1); no track counts until one is chosen.
      expect([completedCount, totalCount]).toEqual([1, 3])
      expect(trackState?.currentTrack).toBeNull()
    })

    test("shows no placeholder count even when track courses are passed", () => {
      const { sections } = build({ passedCourseIds: [203] })
      const placeholder = sections.find((s) => s.trackAction === "choose")
      expect([placeholder?.completed, placeholder?.total]).toEqual([0, 0])
    })

    test("lists every track with its courses", () => {
      const { trackState, programCourses, general, methods } = build()
      const course = (id: number) => ({
        type: "course",
        id,
        title: programCourses.find((c) => c.id === id)?.title,
      })
      expect(trackState?.tracks).toEqual([
        {
          id: general.id,
          title: "General",
          description: general.data.description,
          items: [course(201), course(202)],
        },
        {
          id: methods.id,
          title: "Methods",
          description: methods.data.description,
          items: [course(201), course(203)],
        },
      ])
    })

    test("shows the chosen track between the core and the capstone", () => {
      const { sections, completedCount, totalCount, trackState } = build({
        track: "Methods",
        passedCourseIds: [101, 102, 203, 202],
      })
      expect(sections.map((s) => s.title)).toEqual([
        "Core Courses",
        "Methods courses",
        "Capstone",
      ])
      expect(sectionCourseIds(sections)).toEqual([
        [101, 102],
        [201, 203],
        [301],
      ])
      expect(sections.map((s) => s.trackAction)).toEqual([
        undefined,
        "change",
        undefined,
      ])
      // 202 belongs to the other track, so it does not count.
      expect([completedCount, totalCount]).toEqual([3, 5])
      expect(trackState?.currentTrack?.title).toBe("Methods")
    })

    test("treats a track id that is not in the tree as no track", () => {
      const { sections, trackState } = build({ track: "missing" })
      expect(sections.map((s) => s.title)).toEqual([
        "Core Courses",
        "Track courses",
        "Capstone",
      ])
      expect(trackState?.currentTrack).toBeNull()
    })

    test("titles each group when a track has more than one", () => {
      const root = new RequirementTreeBuilder()
      const track = root
        .addOperator({ operator: "min_number_of", operator_value: "1" })
        .addTrack({ title: "Policy" })
      withCourses(
        track.addOperator({ operator: "all_of", title: "Required" }),
        [1],
      )
      withCourses(
        track.addOperator({
          operator: "min_number_of",
          operator_value: "1",
          title: "Electives",
        }),
        [2, 3],
      )
      const { sections } = buildRequirementSections({
        reqTree: root.serialize(),
        programCourses: [1, 2, 3].map((id) => factories.courses.course({ id })),
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
        ancestorProgramEnrollment: factories.enrollment.programEnrollmentV3({
          track: { id: track.id, title: "Policy" },
        }),
      })
      expect(sections.map((s) => [s.title, s.total, s.trackAction])).toEqual([
        ["Policy: Required", 1, "change"],
        ["Policy: Electives", 1, undefined],
      ])
    })

    test("returns no track state for an untracked program", () => {
      const root = new RequirementTreeBuilder()
      root.addOperator({ operator: "all_of" }).addCourse({ course: 1 })
      const { trackState, otherTrackItems } = buildRequirementSections({
        reqTree: root.serialize(),
        programCourses: [factories.courses.course({ id: 1 })],
        enrollmentsByCourseId: {},
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
      })
      expect(trackState).toBeNull()
      expect(otherTrackItems).toEqual([])
    })

    const itemCourseIds = (items: RequirementSectionItem[]) =>
      items.map((item) =>
        item.kind === "course" ? item.entry.course.id : null,
      )

    test("lists enrolled courses that only another track holds", () => {
      // 201 is in both tracks, so Methods already shows it; 202 is General's.
      const { otherTrackItems } = build({
        track: "Methods",
        passedCourseIds: [101, 201, 202],
      })
      expect(itemCourseIds(otherTrackItems)).toEqual([202])
    })

    test("lists no other-track courses the learner isn't enrolled in", () => {
      const { otherTrackItems } = build({
        track: "Methods",
        passedCourseIds: [101, 203],
      })
      expect(otherTrackItems).toEqual([])
    })

    test("lists enrolled track courses once each, in tree order, before a track is chosen", () => {
      const { otherTrackItems } = build({
        passedCourseIds: [203, 201, 202, 101, 301],
      })
      // 101 and 301 are in core and the capstone, which are shown anyway.
      expect(itemCourseIds(otherTrackItems)).toEqual([201, 202, 203])
    })

    test("lists a program in another track when the learner is enrolled in one of its courses", () => {
      const root = new RequirementTreeBuilder()
      const container = root.addOperator({
        operator: "min_number_of",
        operator_value: "1",
      })
      const policy = container.addTrack({ title: "Policy" })
      withCourses(policy.addOperator({ operator: "all_of" }), [1])
      container
        .addTrack({ title: "Development" })
        .addOperator({ operator: "all_of" })
        .addProgram({ program: 900 })
      const program = factories.programs.program({
        id: 900,
        display_mode: DisplayModeEnum.Course,
        courses: [11],
      })
      const { otherTrackItems } = buildRequirementSections({
        reqTree: root.serialize(),
        programCourses: [factories.courses.course({ id: 1 })],
        enrollmentsByCourseId: { 11: passed(11) },
        programEnrollmentsById: {},
        requiredPrograms: [program],
        requiredProgramModuleCoursesByProgramId: {
          900: [factories.courses.course({ id: 11 })],
        },
        ancestorProgramEnrollment: factories.enrollment.programEnrollmentV3({
          track: { id: policy.id, title: "Policy" },
        }),
      })
      expect(
        otherTrackItems.map((item) =>
          item.kind === "program-as-course" ? item.courseProgram.id : null,
        ),
      ).toEqual([900])
    })

    test("leaves out other-track courses the learner is only enrolled in through a contract", () => {
      const { reqTree, programCourses, methods } = setup()
      const { otherTrackItems } = buildRequirementSections({
        reqTree,
        programCourses,
        enrollmentsByCourseId: {
          202: [
            factories.enrollment.courseEnrollment({
              run: { course: { id: 202 } },
              b2b_contract_id: 5,
            }),
          ],
        },
        programEnrollmentsById: {},
        requiredPrograms: [],
        requiredProgramModuleCoursesByProgramId: {},
        ancestorProgramEnrollment: factories.enrollment.programEnrollmentV3({
          track: { id: methods.id, title: "Methods" },
        }),
      })
      expect(otherTrackItems).toEqual([])
    })

    /**
     * Policy (chosen) holds `policyItem`; Development holds `devItem`.
     * Program 900 is a program-as-course whose only module is course 11.
     */
    const buildWithNestedProgram = (
      policyItem: "program" | "course",
      devItem: "program" | "course",
    ) => {
      const root = new RequirementTreeBuilder()
      const container = root.addOperator({
        operator: "min_number_of",
        operator_value: "1",
      })
      const add = (track: RequirementTreeBuilder, item: string) => {
        const op = track.addOperator({ operator: "all_of" })
        if (item === "program") op.addProgram({ program: 900 })
        else op.addCourse({ course: 11 })
      }
      const policy = container.addTrack({ title: "Policy" })
      add(policy, policyItem)
      add(container.addTrack({ title: "Development" }), devItem)
      const moduleCourse = factories.courses.course({ id: 11 })
      return buildRequirementSections({
        reqTree: root.serialize(),
        programCourses: [moduleCourse],
        enrollmentsByCourseId: { 11: passed(11) },
        programEnrollmentsById: {},
        requiredPrograms: [
          factories.programs.program({
            id: 900,
            display_mode: DisplayModeEnum.Course,
            courses: [11],
          }),
        ],
        requiredProgramModuleCoursesByProgramId: { 900: [moduleCourse] },
        ancestorProgramEnrollment: factories.enrollment.programEnrollmentV3({
          track: { id: policy.id, title: "Policy" },
        }),
      })
    }

    test("does not repeat a course already shown inside a nested program's card", () => {
      expect(
        buildWithNestedProgram("program", "course").otherTrackItems,
      ).toEqual([])
    })

    test("does not list another track's program just for a course already shown", () => {
      expect(
        buildWithNestedProgram("course", "program").otherTrackItems,
      ).toEqual([])
    })
  })

  describe("resolveDisplayedRunAndEnrollment", () => {
    describe("offering a course again after its runs have ended", () => {
      const endedRun = (id: number, startDays: number) =>
        factories.courses.courseRun({
          id,
          start_date: daysFromNow(startDays),
          end_date: daysFromNow(startDays + 30),
          certificate_available_date: daysFromNow(startDays + 30),
          is_self_paced: false,
          is_enrollable: false,
        })
      const openRun = factories.courses.courseRun({
        id: 30,
        start_date: daysFromNow(60),
        end_date: daysFromNow(150),
        certificate_available_date: daysFromNow(150),
        is_self_paced: false,
        is_enrollable: true,
      })
      const enrollmentIn = (
        course: { id: number; title: string },
        run: ReturnType<typeof factories.courses.courseRun>,
        overrides: Parameters<
          typeof factories.enrollment.courseEnrollment
        >[0] = {},
      ) =>
        factories.enrollment.courseEnrollment({
          certificate: null,
          b2b_contract_id: null,
          b2b_organization_id: null,
          ...overrides,
          run: {
            id: run.id,
            start_date: run.start_date,
            end_date: run.end_date,
            certificate_available_date: run.certificate_available_date,
            is_self_paced: run.is_self_paced,
            course: { id: course.id, title: course.title },
          },
        })

      test("shows the open run unenrolled, with the ended enrollments as past runs", () => {
        const older = endedRun(10, -500)
        const newer = endedRun(20, -200)
        const course = factories.courses.course({
          id: 1,
          courseruns: [older, newer, openRun],
          next_run_id: openRun.id,
        })
        const olderEnrollment = enrollmentIn(course, older)
        const newerEnrollment = enrollmentIn(course, newer)

        expect(
          resolveDisplayedRunAndEnrollment(course, [
            olderEnrollment,
            newerEnrollment,
          ]),
        ).toEqual({
          displayedEnrollment: null,
          displayedRun: openRun,
          pastEnrollments: [newerEnrollment, olderEnrollment],
        })
      })

      test("keeps showing the enrollment when any run has a certificate", () => {
        const ended = endedRun(10, -200)
        const course = factories.courses.course({
          id: 1,
          courseruns: [ended, openRun],
          next_run_id: openRun.id,
        })
        const enrollment = enrollmentIn(course, ended, {
          certificate: { uuid: "abc", link: "/certificate/abc/" },
        })

        const resolved = resolveDisplayedRunAndEnrollment(course, [enrollment])
        expect(resolved.displayedEnrollment).toEqual(enrollment)
        expect(resolved.pastEnrollments).toEqual([])
      })

      test("keeps showing the enrollment while its certificates are still to come", () => {
        const ended = {
          ...endedRun(10, -60),
          certificate_available_date: daysFromNow(14),
        }
        const course = factories.courses.course({
          id: 1,
          courseruns: [ended, openRun],
          next_run_id: openRun.id,
        })
        const enrollment = enrollmentIn(course, ended)

        const resolved = resolveDisplayedRunAndEnrollment(course, [enrollment])
        expect(resolved.displayedEnrollment).toEqual(enrollment)
        expect(resolved.pastEnrollments).toEqual([])
      })

      test("offers the next run when a self-paced run's certificate date is still ahead", () => {
        const ended = {
          ...endedRun(10, -60),
          certificate_available_date: daysFromNow(14),
          is_self_paced: true,
        }
        const course = factories.courses.course({
          id: 1,
          courseruns: [ended, openRun],
          next_run_id: openRun.id,
        })
        const enrollment = enrollmentIn(course, ended)

        const resolved = resolveDisplayedRunAndEnrollment(course, [enrollment])
        expect(resolved.displayedRun).toEqual(openRun)
        expect(resolved.pastEnrollments).toEqual([enrollment])
      })

      test("keeps showing the enrollment when a run hasn't ended", () => {
        const ended = endedRun(10, -200)
        const course = factories.courses.course({
          id: 1,
          courseruns: [ended, openRun],
          next_run_id: openRun.id,
        })
        const upcomingEnrollment = enrollmentIn(course, openRun)

        const resolved = resolveDisplayedRunAndEnrollment(course, [
          enrollmentIn(course, ended),
          upcomingEnrollment,
        ])
        expect(resolved.displayedEnrollment).toEqual(upcomingEnrollment)
        expect(resolved.pastEnrollments).toEqual([])
      })

      test("keeps showing the enrollment when the course has no next run", () => {
        const ended = endedRun(10, -200)
        const course = factories.courses.course({
          id: 1,
          courseruns: [ended],
          next_run_id: null,
        })
        const enrollment = enrollmentIn(course, ended)

        const resolved = resolveDisplayedRunAndEnrollment(course, [enrollment])
        expect(resolved.displayedEnrollment).toEqual(enrollment)
        expect(resolved.pastEnrollments).toEqual([])
      })

      test("does not offer the archived run the learner is already in", () => {
        // Ended but still open for enrollment, as mitxonline's archived runs are.
        const archived = { ...endedRun(10, -200), is_enrollable: true }
        const course = factories.courses.course({
          id: 1,
          courseruns: [archived],
          next_run_id: archived.id,
        })
        const enrollment = enrollmentIn(course, archived)

        const resolved = resolveDisplayedRunAndEnrollment(course, [enrollment])
        expect(resolved.displayedEnrollment).toEqual(enrollment)
        expect(resolved.pastEnrollments).toEqual([])
      })

      test("does not offer the next run when it is archived", () => {
        const taken = endedRun(10, -400)
        const archived = { ...endedRun(20, -200), is_enrollable: true }
        const course = factories.courses.course({
          id: 1,
          courseruns: [taken, archived],
          next_run_id: archived.id,
        })
        const enrollment = enrollmentIn(course, taken)

        expect(resolveDisplayedRunAndEnrollment(course, [enrollment])).toEqual({
          displayedEnrollment: enrollment,
          displayedRun: taken,
          pastEnrollments: [],
        })
      })

      test("does not apply on a contract dashboard", () => {
        const ended = endedRun(10, -200)
        const course = factories.courses.course({
          id: 1,
          courseruns: [ended, openRun],
          next_run_id: openRun.id,
        })
        const enrollment = enrollmentIn(course, ended, { b2b_contract_id: 7 })

        const resolved = resolveDisplayedRunAndEnrollment(
          course,
          [enrollment],
          {
            contractId: 7,
          },
        )
        expect(resolved.displayedEnrollment).toEqual(enrollment)
        expect(resolved.pastEnrollments).toEqual([])
      })
    })

    describe("never-enrolled course with an archived run", () => {
      // Ended but still open for enrollment, as mitxonline's archived runs are.
      const archivedRun = factories.courses.courseRun({
        id: 10,
        start_date: daysFromNow(-200),
        end_date: daysFromNow(-100),
        is_enrollable: true,
      })
      const upcomingRun = factories.courses.courseRun({
        id: 20,
        start_date: daysFromNow(30),
        end_date: daysFromNow(120),
        is_enrollable: true,
      })

      test("shows the archived run when it is the only enrollable run", () => {
        const course = factories.courses.course({
          id: 1,
          courseruns: [archivedRun],
          next_run_id: archivedRun.id,
        })

        // The card disables Start on it, as for a closed run.
        expect(resolveDisplayedRunAndEnrollment(course, [])).toEqual({
          displayedEnrollment: null,
          displayedRun: archivedRun,
          pastEnrollments: [],
        })
      })

      test("offers the upcoming run over the archived next run", () => {
        const course = factories.courses.course({
          id: 1,
          courseruns: [archivedRun, upcomingRun],
          next_run_id: archivedRun.id,
        })

        expect(
          resolveDisplayedRunAndEnrollment(course, []).displayedRun,
        ).toEqual(upcomingRun)
      })
    })

    test("variant path: prefers an enrolled run matching the variant over candidate runs", () => {
      // User is enrolled in an older run matching the variant. A newer
      // enrollable candidate also matches. The enrolled run must win.
      const enrolledRun = factories.courses.courseRun({
        id: 11,
        language: LanguageEnum.En,
        variant_industry: VariantIndustryEnum.E,
        variant_length: "",
        is_enrollable: false,
        start_date: "2024-01-01T00:00:00Z",
      })
      const newerCandidateRun = factories.courses.courseRun({
        id: 12,
        language: LanguageEnum.En,
        variant_industry: VariantIndustryEnum.E,
        variant_length: "",
        is_enrollable: true,
        start_date: "2025-06-01T00:00:00Z",
      })
      const course = factories.courses.course({
        id: 1,
        courseruns: [enrolledRun, newerCandidateRun],
        next_run_id: newerCandidateRun.id,
      })
      const variant: SupportedVariant = {
        language: LanguageEnum.En,
        variant_industry: VariantIndustryEnum.E,
        variant_industry_label: "Energy",
        variant_length: "",
        variant_length_label: "Full",
        active: true,
        b2b_only: true,
        default_variant: false,
      }
      const enrollment = factories.enrollment.courseEnrollment({
        run: {
          ...enrolledRun,
          language: LanguageEnum.En,
          variant_industry: VariantIndustryEnum.E,
          variant_length: "",
          course: { id: course.id, title: course.title },
        },
      })

      const resolved = resolveDisplayedRunAndEnrollment(course, [enrollment], {
        variant,
        variantCandidateRuns: [enrolledRun, newerCandidateRun],
      })

      expect(resolved.displayedEnrollment?.run.id).toBe(enrolledRun.id)
      expect(resolved.displayedRun?.id).toBe(enrolledRun.id)
    })

    test("does not pick enrollment from another contract", () => {
      const run = factories.courses.courseRun({
        id: 21,
        b2b_contract: 1,
        courseware_id: "cw-21",
        courseware_url: "https://example.com/21",
        is_enrollable: true,
      })
      const course = factories.courses.course({
        id: 2,
        courseruns: [run],
        next_run_id: run.id,
      })
      const otherContractEnrollment = factories.enrollment.courseEnrollment({
        b2b_contract_id: 2,
        run: {
          ...run,
          course: { id: course.id, title: course.title },
        },
      })

      const resolved = resolveDisplayedRunAndEnrollment(
        course,
        [otherContractEnrollment],
        { contractId: 1 },
      )

      expect(resolved.displayedEnrollment).toBeNull()
    })

    test("picks an enrollment with no contract when its run is in the contract's courseruns", () => {
      // e.g. staff enrolled the learner directly, so the enrollment carries no
      // contract; the API has already scoped courseruns to the contract.
      const run = factories.courses.courseRun({
        id: 2803,
        b2b_contract: null,
        is_enrollable: false,
      })
      const course = factories.courses.course({
        id: 3,
        courseruns: [run],
        next_run_id: null,
      })
      const enrollment = factories.enrollment.courseEnrollment({
        b2b_contract_id: null,
        run: { ...run, course: { id: course.id, title: course.title } },
      })

      const resolved = resolveDisplayedRunAndEnrollment(course, [enrollment], {
        contractId: 1905,
      })

      expect(resolved.displayedEnrollment).toBe(enrollment)
      expect(resolved.displayedRun?.id).toBe(run.id)
    })

    test("ignores a non-contract enrollment in a run outside the contract", () => {
      const contractRun = factories.courses.courseRun({
        id: 41,
        b2b_contract: 1905,
      })
      const course = factories.courses.course({
        id: 4,
        courseruns: [contractRun],
        next_run_id: null,
      })
      const publicEnrollment = factories.enrollment.courseEnrollment({
        b2b_contract_id: null,
        run: { id: 42, course: { id: course.id, title: course.title } },
      })

      const resolved = resolveDisplayedRunAndEnrollment(
        course,
        [publicEnrollment],
        { contractId: 1905 },
      )

      expect(resolved.displayedEnrollment).toBeNull()
    })

    test("variant path: returns best candidate run when user is not enrolled", () => {
      // No enrollment; the enrollable candidate should be picked over the
      // unenrollable one (enrollable-first sort in selectVariantRunForCourse).
      const unenrollableRun = factories.courses.courseRun({
        id: 31,
        language: LanguageEnum.En,
        variant_industry: VariantIndustryEnum.F,
        variant_length: "",
        is_enrollable: false,
        start_date: "2025-01-01T00:00:00Z",
      })
      const enrollableRun = factories.courses.courseRun({
        id: 32,
        language: LanguageEnum.En,
        variant_industry: VariantIndustryEnum.F,
        variant_length: "",
        is_enrollable: true,
        start_date: "2024-06-01T00:00:00Z",
      })
      const course = factories.courses.course({
        id: 3,
        courseruns: [unenrollableRun, enrollableRun],
        next_run_id: enrollableRun.id,
      })
      const variant: SupportedVariant = {
        language: LanguageEnum.En,
        variant_industry: VariantIndustryEnum.F,
        variant_industry_label: "Finance",
        variant_length: "",
        variant_length_label: "Full",
        active: true,
        b2b_only: true,
        default_variant: false,
      }

      const resolved = resolveDisplayedRunAndEnrollment(course, [], {
        variant,
        variantCandidateRuns: [unenrollableRun, enrollableRun],
      })

      expect(resolved.displayedEnrollment).toBeNull()
      expect(resolved.displayedRun?.id).toBe(enrollableRun.id)
    })

    test("does not surface a variant enrollment when the default variant is active", () => {
      // Regression: user enrolls in Spanish run, then switches picker back to
      // English default variant. The Spanish enrollment must be excluded and
      // the English run must be the displayedRun.
      const englishRun = factories.courses.courseRun({
        id: 41,
        language: LanguageEnum.En,
        variant_industry: "",
        variant_length: "",
        is_enrollable: true,
        b2b_contract: 5,
      })
      const spanishRun = factories.courses.courseRun({
        id: 42,
        language: LanguageEnum.EsEs,
        variant_industry: "",
        variant_length: "",
        is_enrollable: true,
        b2b_contract: 5,
      })
      const course = factories.courses.course({
        id: 4,
        courseruns: [englishRun, spanishRun],
        next_run_id: englishRun.id,
      })
      const spanishEnrollment = factories.enrollment.courseEnrollment({
        b2b_contract_id: 5,
        run: {
          ...spanishRun,
          language: LanguageEnum.EsEs,
          course: { id: course.id, title: course.title },
        },
      })
      const defaultEnglishVariant: SupportedVariant = {
        language: LanguageEnum.En,
        variant_industry: "",
        variant_industry_label: "Original",
        variant_length: "",
        variant_length_label: "Full",
        active: true,
        b2b_only: true,
        default_variant: true,
      }

      const resolved = resolveDisplayedRunAndEnrollment(
        course,
        [spanishEnrollment],
        { contractId: 5, variant: defaultEnglishVariant },
      )

      expect(resolved.displayedEnrollment).toBeNull()
      expect(resolved.displayedRun?.id).toBe(englishRun.id)
    })

    test("non-enrollable fallback: picks the run with the most recent start_date when no runs are enrollable and next_run_id is null", () => {
      // Regression: capstone exams have next_run_id=null and is_enrollable=false
      // on all runs. The stale (older) run must NOT be picked just because it
      // appears first in the courseruns array.
      const staleRun = factories.courses.courseRun({
        id: 563,
        title: "[WRONG] Supply Chain Exam - Stale 2023 Run",
        is_enrollable: false,
        start_date: "2023-09-01T00:00:00Z",
      })
      const currentRun = factories.courses.courseRun({
        id: 564,
        title: "[CORRECT] Supply Chain Exam - Current 2026 Run",
        is_enrollable: false,
        start_date: "2026-03-01T00:00:00Z",
      })
      const course = factories.courses.course({
        // API returns stale run first — our fix must ignore array order
        courseruns: [staleRun, currentRun],
        next_run_id: null,
      })

      const resolved = resolveDisplayedRunAndEnrollment(course, [])

      expect(resolved.displayedEnrollment).toBeNull()
      expect(resolved.displayedRun?.id).toBe(currentRun.id)
    })
  })
})

// ---------------------------------------------------------------------------
// Variant picker model helpers
// ---------------------------------------------------------------------------

// The labels mitxonline sends for each code, so fixtures look like API data.
const API_INDUSTRY_LABELS: Record<string, string> = {
  "": "Original",
  E: "Energy",
  F: "Finance",
  HC: "Healthcare",
}
const API_LENGTH_LABELS: Record<string, string> = { "": "Full", S: "Short" }

const makeVariant = (
  overrides: Partial<SupportedVariant> = {},
): SupportedVariant => {
  const industry = overrides.variant_industry ?? ""
  const length = overrides.variant_length ?? ""
  return {
    language: LanguageEnum.En,
    variant_industry: industry,
    variant_industry_label: API_INDUSTRY_LABELS[industry] ?? industry,
    variant_length: length,
    variant_length_label: API_LENGTH_LABELS[length] ?? length,
    active: true,
    b2b_only: true,
    default_variant: false,
    ...overrides,
  }
}

const makeRun = (overrides: Partial<BaseCourseRun> = {}): BaseCourseRun => ({
  id: 1,
  course_id: 1,
  title: "Test Run",
  courseware_id: "course-v1:test+run",
  courseware_url: "https://example.com",
  run_tag: "R1",
  course_number: "T101",
  language: LanguageEnum.En,
  language_label: "",
  variant_industry_label: "Original",
  variant_length_label: "Full",
  enrollment_modes: [],
  is_upgradable: false,
  is_enrollable: true,
  is_archived: false,
  ...overrides,
})

describe("buildVariantKey", () => {
  test("encodes language, industry, and length into a stable string", () => {
    expect(
      buildVariantKey(
        makeVariant({
          language: LanguageEnum.En,
          variant_industry: "",
          variant_length: "",
        }),
      ),
    ).toBe("language:en|industry:|length:")
  })

  test("includes a non-empty industry value", () => {
    expect(
      buildVariantKey(makeVariant({ variant_industry: VariantIndustryEnum.E })),
    ).toBe("language:en|industry:E|length:")
  })

  test("includes a non-empty length value", () => {
    expect(
      buildVariantKey(makeVariant({ variant_length: VariantLengthEnum.S })),
    ).toBe("language:en|industry:|length:S")
  })

  test("encodes all three dimensions together", () => {
    expect(
      buildVariantKey(
        makeVariant({
          language: LanguageEnum.EsEs,
          variant_industry: VariantIndustryEnum.Hc,
          variant_length: "",
        }),
      ),
    ).toBe("language:es_ES|industry:HC|length:")
  })
})

describe("buildVariantLabel", () => {
  test("returns language name with General and Full defaults when no modifiers set", () => {
    expect(buildVariantLabel(makeVariant({ language: LanguageEnum.En }))).toBe(
      "English • General • Full",
    )
  })

  test("uses the Spanish native name for es_ES, capitalized", () => {
    const label = buildVariantLabel(
      makeVariant({ language: LanguageEnum.EsEs }),
    )
    // Exact ICU/CLDR wording (e.g. whether it disambiguates with "de España")
    // can vary across Node/ICU versions — only assert the part this test
    // owns: the name is capitalized and the industry/length suffix is intact.
    expect(label).toMatch(/^Español\b/)
    expect(label.endsWith("• General • Full")).toBe(true)
  })

  test("capitalizes only the first word of a multi-word language name", () => {
    const originalDisplayNames = Intl.DisplayNames
    const intlWithDisplayNames = Intl as unknown as {
      DisplayNames: typeof Intl.DisplayNames
    }
    try {
      // Make the test independent of the host Node/ICU/CLDR data.
      intlWithDisplayNames.DisplayNames = class {
        of() {
          return "español latinoamericano"
        }
      } as unknown as typeof Intl.DisplayNames

      const label = buildVariantLabel(
        makeVariant({ language: "es-419" as never }),
      )
      expect(label).toBe("Español latinoamericano • General • Full")
    } finally {
      intlWithDisplayNames.DisplayNames = originalDisplayNames
    }
  })

  test("includes the industry label when variant_industry is set", () => {
    expect(
      buildVariantLabel(
        makeVariant({ variant_industry: VariantIndustryEnum.F }),
      ),
    ).toBe("English • Finance • Full")
  })

  test("includes the length label when variant_length is set", () => {
    expect(
      buildVariantLabel(makeVariant({ variant_length: VariantLengthEnum.S })),
    ).toBe("English • General • Short")
  })

  test("combines all three when all dimensions are set", () => {
    expect(
      buildVariantLabel(
        makeVariant({
          language: LanguageEnum.En,
          variant_industry: VariantIndustryEnum.Hc,
          variant_length: "",
        }),
      ),
    ).toBe("English • Healthcare • Full")
  })

  test("uses the API label for an industry code Learn doesn't know", () => {
    expect(
      buildVariantLabel(
        makeVariant({
          variant_industry: "M" as never,
          variant_industry_label: "Manufacturing",
        }),
      ),
    ).toBe("English • Manufacturing • Full")
  })

  test("falls back to the industry code when the API label is empty", () => {
    expect(
      buildVariantLabel(
        makeVariant({
          variant_industry: "XY" as never,
          variant_industry_label: "",
        }),
      ),
    ).toBe("English • XY • Full")
  })

  test("falls back to the length code when the API label is empty", () => {
    expect(
      buildVariantLabel(
        makeVariant({
          variant_length: "XZ" as never,
          variant_length_label: "",
        }),
      ),
    ).toBe("English • General • XZ")
  })
})

describe("sortVariants", () => {
  test("groups the default's language first, then orders other languages alphabetically", () => {
    // French is the default. Its label "Français" sorts alphabetically AFTER
    // "English" and "Español", so the only reason the French variants lead is
    // the default-language grouping rule — not alphabetical order.
    const def = makeVariant({
      language: LanguageEnum.Fr,
      default_variant: true,
    })
    const frEnergyFull = makeVariant({
      language: LanguageEnum.Fr,
      variant_industry: VariantIndustryEnum.E,
      variant_length: "",
    })
    const frEnergyShort = makeVariant({
      language: LanguageEnum.Fr,
      variant_industry: VariantIndustryEnum.E,
      variant_length: VariantLengthEnum.S,
    })
    const frFinance = makeVariant({
      language: LanguageEnum.Fr,
      variant_industry: VariantIndustryEnum.F,
    })
    const english = makeVariant({ language: LanguageEnum.En })
    const spanish = makeVariant({ language: LanguageEnum.EsEs })

    const input = [
      spanish,
      frFinance,
      english,
      def,
      frEnergyShort,
      frEnergyFull,
    ]

    expect(sortVariants(input)).toEqual([
      // default always first
      def,
      // rest of the default's language (French), by industry then length:
      // Energy < Finance, with Energy's Full < Short tie-break on length
      frEnergyFull,
      frEnergyShort,
      frFinance,
      // then the other languages alphabetically: English < Español
      english,
      spanish,
    ])
    // input is not mutated
    expect(input[0]).toBe(spanish)
  })

  test("with no default variant, orders purely alphabetically by language", () => {
    // No variant has default_variant: true, so there is no language to hoist
    // and ordering falls through to the alphabetical language comparison.
    const french = makeVariant({ language: LanguageEnum.Fr })
    const english = makeVariant({ language: LanguageEnum.En })
    const spanish = makeVariant({ language: LanguageEnum.EsEs })

    // English < Español < Français
    expect(sortVariants([french, spanish, english])).toEqual([
      english,
      spanish,
      french,
    ])
  })
})

describe("selectVariantRunForCourse", () => {
  test("returns null for an empty runs list", () => {
    expect(selectVariantRunForCourse([], makeVariant())).toBeNull()
  })

  test("returns null when no run matches the selected language", () => {
    const run = makeRun({ language: LanguageEnum.EsEs })
    expect(
      selectVariantRunForCourse(
        [run],
        makeVariant({ language: LanguageEnum.Fr }),
      ),
    ).toBeNull()
  })

  test("returns the run that matches the selected language", () => {
    const enRun = makeRun({ id: 1, language: LanguageEnum.En })
    const esRun = makeRun({ id: 2, language: LanguageEnum.EsEs })
    expect(
      selectVariantRunForCourse(
        [enRun, esRun],
        makeVariant({ language: LanguageEnum.EsEs }),
      ),
    ).toBe(esRun)
  })

  test("returns null when no run matches the selected industry", () => {
    const run = makeRun({
      language: LanguageEnum.En,
      variant_industry: VariantIndustryEnum.E,
    })
    expect(
      selectVariantRunForCourse(
        [run],
        makeVariant({ variant_industry: VariantIndustryEnum.F }),
      ),
    ).toBeNull()
  })

  test("does not match a run with a non-empty industry when variant_industry is empty (exact match)", () => {
    const run = makeRun({
      id: 5,
      language: LanguageEnum.En,
      variant_industry: VariantIndustryEnum.E,
    })
    expect(
      selectVariantRunForCourse([run], makeVariant({ variant_industry: "" })),
    ).toBeNull()
  })

  test("returns null when no run matches the selected length", () => {
    const run = makeRun({
      language: LanguageEnum.En,
      variant_length: "",
    })
    expect(
      selectVariantRunForCourse(
        [run],
        makeVariant({ variant_length: VariantLengthEnum.S }),
      ),
    ).toBeNull()
  })

  test("does not match a run with a non-empty length when variant_length is empty (exact match)", () => {
    const run = makeRun({
      id: 7,
      language: LanguageEnum.En,
      variant_length: VariantLengthEnum.S,
    })
    expect(
      selectVariantRunForCourse([run], makeVariant({ variant_length: "" })),
    ).toBeNull()
  })

  test("among same-enrollability runs, prefers the latest start date", () => {
    const nearFuture = makeRun({ id: 1, start_date: "2099-01-01T00:00:00Z" })
    const farFuture = makeRun({ id: 2, start_date: "2099-12-31T00:00:00Z" })
    expect(
      selectVariantRunForCourse([farFuture, nearFuture], makeVariant()),
    ).toBe(farFuture)
  })

  test("prefers any upcoming date over any past date", () => {
    const past = makeRun({ id: 1, start_date: "2020-01-01T00:00:00Z" })
    const future = makeRun({ id: 2, start_date: "2099-01-01T00:00:00Z" })
    expect(selectVariantRunForCourse([past, future], makeVariant())).toBe(
      future,
    )
  })

  test("among past-only runs, picks the most recent", () => {
    const older = makeRun({ id: 1, start_date: "2020-01-01T00:00:00Z" })
    const newer = makeRun({ id: 2, start_date: "2023-06-15T00:00:00Z" })
    expect(selectVariantRunForCourse([older, newer], makeVariant())).toBe(newer)
  })

  test("prefers an enrollable run that hasn't ended over a newer archived one", () => {
    const underway = makeRun({
      id: 1,
      is_enrollable: true,
      start_date: daysFromNow(-60),
      end_date: daysFromNow(30),
    })
    const archived = makeRun({
      id: 2,
      is_enrollable: true,
      start_date: daysFromNow(-40),
      end_date: daysFromNow(-10),
    })
    const closed = makeRun({
      id: 3,
      is_enrollable: false,
      start_date: daysFromNow(-20),
      end_date: daysFromNow(60),
    })
    expect(
      selectVariantRunForCourse([closed, archived, underway], makeVariant()),
    ).toBe(underway)
    expect(selectVariantRunForCourse([closed, archived], makeVariant())).toBe(
      archived,
    )
  })

  test("runs with no start date are ranked last", () => {
    const noDate = makeRun({ id: 1, start_date: null })
    const past = makeRun({ id: 2, start_date: "2020-01-01T00:00:00Z" })
    expect(selectVariantRunForCourse([noDate, past], makeVariant())).toBe(past)
  })
})

describe("filterVariantSiblings", () => {
  test("returns enrollments with the same variant as current, excluding current itself", () => {
    const courseId = 1
    const current = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
    })
    const sameVariant = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
    })
    const differentLanguage = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "de",
        variant_industry: undefined,
        variant_length: undefined,
      },
    })

    expect(
      filterVariantSiblings([current, sameVariant, differentLanguage], current),
    ).toEqual([sameVariant])
  })

  test("excludes the current enrollment even when its variant fields match exactly", () => {
    const enrollment = factories.enrollment.courseEnrollment({
      run: {
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
    })
    expect(filterVariantSiblings([enrollment], enrollment)).toEqual([])
  })

  test("treats undefined and empty string as the same value for all three variant fields", () => {
    const courseId = 99
    const current = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: undefined,
        variant_industry: undefined,
        variant_length: undefined,
      },
    })
    const withEmpty = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "",
        variant_industry: "",
        variant_length: "",
      },
    })
    expect(filterVariantSiblings([current, withEmpty], current)).toEqual([
      withEmpty,
    ])
  })

  test("excludes enrollments that differ in variant_industry", () => {
    const courseId = 42
    const current = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: "",
        variant_length: "",
      },
    })
    const otherIndustry = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: "E",
        variant_length: "",
      },
    })
    expect(filterVariantSiblings([current, otherIndustry], current)).toEqual([])
  })

  test("excludes enrollments that differ in variant_length", () => {
    const courseId = 42
    const current = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: "",
        variant_length: "",
      },
    })
    const otherLength = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: "",
        variant_length: "S",
      },
    })
    expect(filterVariantSiblings([current, otherLength], current)).toEqual([])
  })

  test("returns empty array when no siblings match the variant", () => {
    const current = factories.enrollment.courseEnrollment({
      run: { language: "en", variant_industry: "", variant_length: "" },
    })
    const different = factories.enrollment.courseEnrollment({
      run: { language: "fr", variant_industry: "", variant_length: "" },
    })
    expect(filterVariantSiblings([current, different], current)).toEqual([])
  })

  test("excludes enrollments from a different course even when variant fields match", () => {
    const current = factories.enrollment.courseEnrollment({
      run: {
        course: { id: 1 },
        language: "en",
        variant_industry: "",
        variant_length: "",
      },
    })
    const otherCourse = factories.enrollment.courseEnrollment({
      run: {
        course: { id: 2 },
        language: "en",
        variant_industry: "",
        variant_length: "",
      },
    })
    expect(filterVariantSiblings([current, otherCourse], current)).toEqual([])
  })

  test("orders siblings by start_date, most recent first, regardless of input order", () => {
    const courseId = 7
    const current = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
    })
    const oldest = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
        start_date: "2019-01-01T00:00:00Z",
      },
    })
    const middle = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
        start_date: "2022-01-01T00:00:00Z",
      },
    })
    const newest = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
        start_date: "2024-01-01T00:00:00Z",
      },
    })

    expect(filterVariantSiblings([oldest, newest, middle], current)).toEqual([
      newest,
      middle,
      oldest,
    ])
  })
})

describe("pickDisplayedHomeEnrollments", () => {
  test("reduces multiple same-variant enrollments for a course to one card", () => {
    const courseId = 10
    const a = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
      certificate: null,
      grades: [],
    })
    const b = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
      certificate: null,
      grades: [],
    })
    expect(pickDisplayedHomeEnrollments([a, b])).toHaveLength(1)
  })

  test("picks the run in progress over an ended run holding the certificate", () => {
    const courseId = 10
    const endedWithCert = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
        start_date: daysFromNow(-400),
        end_date: daysFromNow(-300),
      },
      certificate: { uuid: "cert-abc", link: "/certificate/cert-abc/" },
      grades: [factories.enrollment.grade({ grade: 0.9 })],
    })
    const inProgress = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
        start_date: daysFromNow(-30),
        end_date: daysFromNow(30),
      },
      certificate: null,
      grades: [factories.enrollment.grade({ grade: 0.6 })],
    })
    expect(pickDisplayedHomeEnrollments([endedWithCert, inProgress])).toEqual([
      inProgress,
    ])
  })

  test("keeps enrollments for different variants of the same course as separate cards", () => {
    const courseId = 10
    const english = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
      certificate: null,
      grades: [],
    })
    const german = factories.enrollment.courseEnrollment({
      run: {
        course: { id: courseId },
        language: "de",
        variant_industry: undefined,
        variant_length: undefined,
      },
      certificate: null,
      grades: [],
    })
    expect(pickDisplayedHomeEnrollments([english, german])).toHaveLength(2)
  })

  test("keeps enrollments for different courses as separate cards", () => {
    const a = factories.enrollment.courseEnrollment({
      run: {
        course: { id: 1 },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
      certificate: null,
      grades: [],
    })
    const b = factories.enrollment.courseEnrollment({
      run: {
        course: { id: 2 },
        language: "en",
        variant_industry: undefined,
        variant_length: undefined,
      },
      certificate: null,
      grades: [],
    })
    expect(pickDisplayedHomeEnrollments([a, b])).toHaveLength(2)
  })

  test("returns a single enrollment unchanged", () => {
    const enrollment = factories.enrollment.courseEnrollment({
      certificate: null,
      grades: [],
    })
    expect(pickDisplayedHomeEnrollments([enrollment])).toEqual([enrollment])
  })
})

describe("getCourseDetailsLink", () => {
  const course = (hasLiveProductPage: boolean) =>
    factories.enrollment.courseEnrollment({
      run: {
        course: {
          readable_id: "course-v1:MITx+1.00x",
          has_live_product_page: hasLiveProductPage,
        },
      },
    }).run.course

  test("links to the course page when it is live", () => {
    expect(getCourseDetailsLink(course(true), false)).toBe(
      "/courses/course-v1:MITx+1.00x",
    )
  })

  test.each([
    { hasLiveProductPage: false, isContractResource: false },
    { hasLiveProductPage: true, isContractResource: true },
    { hasLiveProductPage: false, isContractResource: true },
  ])(
    "returns null when has_live_product_page=$hasLiveProductPage and isContractResource=$isContractResource",
    ({ hasLiveProductPage, isContractResource }) => {
      expect(
        getCourseDetailsLink(course(hasLiveProductPage), isContractResource),
      ).toBeNull()
    },
  )
})

describe("getProgramDetailsLink", () => {
  test.each([
    { displayMode: null, expected: "/programs/program-v1:MITx+P" },
    {
      displayMode: DisplayModeEnum.Course,
      expected: "/courses/p/program-v1:MITx+P",
    },
  ])(
    "links to the product page for display_mode=$displayMode",
    ({ displayMode, expected }) => {
      expect(
        getProgramDetailsLink(
          { readable_id: "program-v1:MITx+P", display_mode: displayMode },
          true,
        ),
      ).toBe(expected)
    },
  )

  test("returns null when the page is not live", () => {
    expect(
      getProgramDetailsLink(
        { readable_id: "program-v1:MITx+P", display_mode: null },
        false,
      ),
    ).toBeNull()
  })
})

describe("v2ProgramHasLiveProductPage", () => {
  const program = ({
    live = true,
    pageLive = true,
    includeInLearnCatalog = true,
  }: {
    live?: boolean
    pageLive?: boolean
    includeInLearnCatalog?: boolean | null
  }) =>
    factories.programs.program({
      live,
      page: { live: pageLive, include_in_learn_catalog: includeInLearnCatalog },
    })

  test("is true when the program and its page are live and in the catalog", () => {
    expect(v2ProgramHasLiveProductPage(program({}))).toBe(true)
  })

  test.each([
    { live: false },
    { pageLive: false },
    { includeInLearnCatalog: false },
    { includeInLearnCatalog: null },
  ])("is false for %o", (overrides) => {
    expect(v2ProgramHasLiveProductPage(program(overrides))).toBe(false)
  })

  test("is false when the program has no page", () => {
    expect(v2ProgramHasLiveProductPage({ ...program({}), page: null })).toBe(
      false,
    )
  })
})
