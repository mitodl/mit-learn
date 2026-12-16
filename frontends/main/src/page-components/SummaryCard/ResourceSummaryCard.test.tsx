import React from "react"
import * as NiceModal from "@ebay/nice-modal-react"
import { renderWithProviders, screen, user } from "@/test-utils"
import { factories, setMockResponse, urls } from "api/test-utils"
import type { User } from "api/hooks/user"
import {
  AddToLearningPathDialog,
  AddToUserListDialog,
} from "../Dialogs/AddToListDialog"
import { ResourceSummaryCard } from "./ResourceSummaryCard"
import type { ResourceSummaryCardProps } from "./ResourceSummaryCard"

jest.mock("@ebay/nice-modal-react", () => {
  const actual = jest.requireActual("@ebay/nice-modal-react")
  const show = jest.fn()
  return {
    __esModule: true,
    ...actual,
    show,
    default: { ...actual.default, show },
  }
})

const setup = ({
  me = { is_authenticated: false },
  props = {},
}: {
  me?: Partial<User>
  props?: Partial<ResourceSummaryCardProps>
} = {}) => {
  const resource = factories.learningResources.course({
    free: false,
    prices: ["3750"],
    certification: true,
  })
  setMockResponse.get(urls.userMe.get(), me)
  if (me.is_authenticated) {
    setMockResponse.get(urls.userLists.membershipList(), [])
    setMockResponse.get(urls.learningPaths.membershipList(), [])
  }
  renderWithProviders(
    <ResourceSummaryCard
      resource={resource}
      layout="medium"
      headingLevel={3}
      {...props}
    />,
  )
  return { resource }
}

beforeEach(() => {
  jest.clearAllMocks()
})

describe("ResourceSummaryCard", () => {
  test("links the title to the resource's page", () => {
    const { resource } = setup()
    expect(
      screen.getByRole("link", { name: new RegExp(resource.title) }),
    ).toHaveAttribute("href", resource.learn_url)
  })

  test("the bookmark opens Add to List for signed-in users", async () => {
    const { resource } = setup({ me: { is_authenticated: true } })
    await user.click(
      await screen.findByRole("button", {
        name: `Bookmark: ${resource.title}`,
      }),
    )
    expect(NiceModal.show).toHaveBeenLastCalledWith(AddToUserListDialog, {
      resourceId: resource.id,
    })
  })

  test("the bookmark asks signed-out visitors to sign up", async () => {
    const { resource } = setup()
    await user.click(
      await screen.findByRole("button", {
        name: `Bookmark: ${resource.title}`,
      }),
    )
    expect(screen.getByRole("dialog")).toHaveTextContent("Sign Up")
  })

  test("learning path editors also get Add to Learning Path", async () => {
    const { resource } = setup({
      me: { is_authenticated: true, is_learning_path_editor: true },
    })
    await user.click(
      await screen.findByRole("button", {
        name: `Add to learning path: ${resource.title}`,
      }),
    )
    expect(NiceModal.show).toHaveBeenLastCalledWith(AddToLearningPathDialog, {
      resourceId: resource.id,
    })
  })

  test("hide leaves parts out", async () => {
    const { resource } = setup({ props: { hide: ["price", "actions"] } })
    await screen.findByRole("link", { name: new RegExp(resource.title) })
    expect(screen.queryByText("$3,750")).toBeNull()
    expect(screen.queryByRole("button")).toBeNull()
  })

  test("shows a skeleton while loading", () => {
    setMockResponse.get(urls.userMe.get(), { is_authenticated: false })
    renderWithProviders(
      <ResourceSummaryCard isLoading layout="large" headingLevel={3} />,
    )
    expect(screen.getByRole("article")).toHaveAttribute("aria-busy", "true")
  })
})
