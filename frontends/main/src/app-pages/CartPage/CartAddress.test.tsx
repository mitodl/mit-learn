import React from "react"
import { makeRequest } from "api/test-utils"
import { urls as mitxUrls } from "api/mitxonline-test-utils"
import type { User } from "@mitodl/mitxonline-api-axios/v0"
import {
  renderWithProviders,
  screen,
  setMockResponse,
  user,
  waitFor,
  within,
} from "@/test-utils"
import CartAddress, { useCartAddress } from "./CartAddress"
import { UK_COUNTRIES, ukProfile } from "./test-utils"

const target = { type: "course_run" as const, id: 5 }
const eligibilityUrl = mitxUrls.enrollmentEligibility.courseRun(target.id)

const Harness: React.FC<{ onContinue?: () => void }> = ({
  onContinue = jest.fn(),
}) => {
  const address = useCartAddress()
  return (
    <>
      <CartAddress
        address={address}
        target={target}
        busy={false}
        onContinue={onContinue}
      />
      {/* Stands in for the payment section's Continue. */}
      <button type="submit" form={address.formId}>
        Submit
      </button>
      <output aria-label="checked">{String(address.checked)}</output>
    </>
  )
}

const patchCalls = () =>
  jest
    .mocked(makeRequest)
    .mock.calls.filter(
      ([request]) =>
        request.method === "patch" && request.url === mitxUrls.userMe.get(),
    )

/** A UK profile. The profile the API returns is the last one saved. */
const setupUser = (overrides: Partial<User> = {}) => {
  let profile = ukProfile(overrides)
  setMockResponse.get(mitxUrls.userMe.get(), () => profile)
  setMockResponse.get(mitxUrls.countries.list(), UK_COUNTRIES)
  setMockResponse.patch(mitxUrls.userMe.get(), () => {
    const [request] = patchCalls().at(-1)!
    const body = request.body as Pick<User, "legal_address">
    // MITx Online recomputes what's missing from the saved profile.
    profile = {
      ...profile,
      legal_address: body.legal_address,
      compliance_missing_fields: [],
    }
    return profile
  })
  return profile
}

const setEligibility = (
  response: { reason_code?: string; missing_fields?: string[] },
  code = 200,
) =>
  setMockResponse.post(
    eligibilityUrl,
    {
      enrollable: !response.reason_code,
      reason_code: response.reason_code ?? null,
      missing_fields: response.missing_fields ?? [],
    },
    { code },
  )

const getSection = () =>
  screen.getByRole("region", { name: "Name and address" })
const textbox = (name: string) => screen.getByRole("textbox", { name })
const getChecked = () => screen.getByRole("status", { name: "checked" })

/** Opens the form with Edit and changes the city. */
const editCity = async (city: string) => {
  await user.click(await screen.findByRole("button", { name: "Edit" }))
  await user.clear(textbox("City"))
  await user.type(textbox("City"), city)
}

describe("CartAddress", () => {
  test("shows a complete profile as a summary, without the year of birth", async () => {
    const profile = setupUser()
    renderWithProviders(<Harness />)

    await waitFor(() =>
      expect(getSection()).toHaveTextContent(
        "Ada Lovelace 1 Main St London United Kingdom",
      ),
    )
    expect(getSection()).not.toHaveTextContent(
      String(profile.user_profile?.year_of_birth),
    )
  })

  test("Why? explains what the name and address are for", async () => {
    setupUser()
    renderWithProviders(<Harness />)
    const why = await within(getSection()).findByRole("button", {
      name: "Why?",
    })
    const explanation = screen.getByText(/U.S. export regulations/)
    expect(why).toHaveAttribute("aria-expanded", "false")
    expect(explanation).not.toBeVisible()

    await user.click(why)

    expect(why).toHaveAttribute("aria-expanded", "true")
    expect(why).toHaveAttribute("aria-controls", explanation.id)
    expect(explanation).toBeVisible()
  })

  test("shows a US state by name, with the postal code", async () => {
    setupUser({
      legal_address: {
        first_name: "Ada",
        last_name: "Lovelace",
        country: "US",
        state: "US-MA",
        street_address_1: "1 Main St",
        city: "Boston",
        postal_code: "02139",
      },
    })
    setMockResponse.get(mitxUrls.countries.list(), [
      {
        code: "US",
        name: "United States",
        states: [{ code: "US-MA", name: "Massachusetts" }],
      },
    ])
    renderWithProviders(<Harness />)

    await waitFor(() =>
      expect(getSection()).toHaveTextContent("Boston, Massachusetts 02139"),
    )
  })

  test("says so when the profile can't be loaded", async () => {
    setupUser()
    setMockResponse.get(mitxUrls.userMe.get(), null, { code: 500 })
    renderWithProviders(<Harness />)

    await screen.findByText(
      "We couldn't load your name and address. Please refresh the page to try again.",
    )
  })

  test("shows an incomplete profile as the form, with no buttons of its own", async () => {
    setupUser({ compliance_missing_fields: ["city"] })
    renderWithProviders(<Harness />)

    const city = await within(getSection()).findByRole("textbox", {
      name: "City",
    })
    const form = city.closest("form")
    expect(form).not.toBeNull()
    expect(within(form!).queryByRole("button")).not.toBeInTheDocument()
  })

  test("submitting the incomplete form saves, checks and continues", async () => {
    setupUser({ compliance_missing_fields: ["city"] })
    setEligibility({})
    const onContinue = jest.fn()
    renderWithProviders(<Harness onContinue={onContinue} />)

    await user.click(await screen.findByRole("button", { name: "Submit" }))

    await waitFor(() => expect(onContinue).toHaveBeenCalledTimes(1))
    expect(patchCalls()).toHaveLength(1)
    expect(getChecked()).toHaveTextContent("true")
  })

  test("the incomplete form stays open when its check rejects the saved profile", async () => {
    setupUser({ compliance_missing_fields: ["city"] })
    setEligibility({ reason_code: "CS_701", missing_fields: ["last_name"] })
    const onContinue = jest.fn()
    renderWithProviders(<Harness onContinue={onContinue} />)

    await user.click(await screen.findByRole("button", { name: "Submit" }))

    await waitFor(() => expect(textbox("Last Name")).toHaveFocus())
    screen.getByText(
      "We couldn't verify some of your details. Please check the highlighted fields and try again.",
    )
    expect(onContinue).not.toHaveBeenCalled()
  })

  test("explains a rejection of a field the country doesn't show", async () => {
    setupUser()
    setEligibility({ reason_code: "CS_701", missing_fields: ["state"] })
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Save" }))

    const notice = await screen.findByText(
      "We couldn't verify your address. Please review it and try again.",
    )
    await waitFor(() => expect(document.activeElement).toContainElement(notice))
    expect(document.activeElement).not.toBe(document.body)
  })

  test("Edit opens the form with focus on the first field", async () => {
    setupUser()
    renderWithProviders(<Harness />)

    await user.click(await screen.findByRole("button", { name: "Edit" }))

    await waitFor(() => expect(textbox("First Name")).toHaveFocus())
  })

  test("Save writes the profile, checks it and shows the new address with focus on Edit", async () => {
    setupUser()
    setEligibility({})
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Save" }))

    const edit = await screen.findByRole("button", { name: "Edit" })
    expect(getSection()).toHaveTextContent("Leeds")
    expect(edit).toHaveFocus()
    expect(getChecked()).toHaveTextContent("true")
  })

  test("a rejected Save keeps the form open with focus on the first rejected field", async () => {
    setupUser()
    setEligibility({ reason_code: "CS_701", missing_fields: ["last_name"] })
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Save" }))

    await waitFor(() => expect(textbox("Last Name")).toHaveFocus())
    expect(textbox("Last Name")).toHaveAttribute("aria-invalid", "true")
  })

  test("Cancel after a rejected Save shows the saved address, unchecked, and Edit starts over", async () => {
    setupUser()
    setEligibility({})
    renderWithProviders(<Harness />)
    await editCity("Leeds")
    await user.click(screen.getByRole("button", { name: "Save" }))
    await waitFor(() => expect(getChecked()).toHaveTextContent("true"))
    setEligibility({ reason_code: "CS_701", missing_fields: ["last_name"] })
    await editCity("York")
    await user.click(screen.getByRole("button", { name: "Save" }))
    await waitFor(() => expect(textbox("Last Name")).toHaveFocus())

    await user.click(screen.getByRole("button", { name: "Cancel" }))

    const edit = await screen.findByRole("button", { name: "Edit" })
    expect(getSection()).toHaveTextContent("York")
    expect(edit).toHaveFocus()
    expect(getChecked()).toHaveTextContent("false")

    await user.click(edit)
    expect(textbox("Last Name")).toHaveAttribute("aria-invalid", "false")
  })

  test("a declined check (CS_700) shows the final message instead of the form", async () => {
    setupUser()
    setEligibility({ reason_code: "CS_700" })
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Save" }))

    const message = await within(getSection()).findByText(
      "We can't complete your enrollment. Error code: CS_700.",
    )
    expect(document.activeElement).not.toBe(document.body)
    expect(document.activeElement).toContainElement(message)
    expect(within(getSection()).queryByRole("textbox")).not.toBeInTheDocument()
    expect(
      within(getSection()).queryByRole("button", { name: "Why?" }),
    ).not.toBeInTheDocument()
  })

  test("a check that can't answer (throttled) counts as passed", async () => {
    setupUser()
    setEligibility({}, 429)
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Save" }))

    await screen.findByRole("button", { name: "Edit" })
    expect(getChecked()).toHaveTextContent("true")
  })

  test("double-clicking Save saves once", async () => {
    setupUser()
    setEligibility({})
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.dblClick(screen.getByRole("button", { name: "Save" }))

    await screen.findByRole("button", { name: "Edit" })
    expect(patchCalls()).toHaveLength(1)
  })
})
