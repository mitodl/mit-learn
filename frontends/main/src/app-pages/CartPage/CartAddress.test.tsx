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

const Harness: React.FC<{ onContinue?: () => void }> = ({
  onContinue = jest.fn(),
}) => {
  const address = useCartAddress()
  return (
    <>
      <CartAddress address={address} busy={false} onContinue={onContinue} />
      {/* Stands in for the payment section's Continue. */}
      <button type="submit" form={address.formId}>
        Submit
      </button>
    </>
  )
}

/** Checkout runs the export compliance check; the cart never calls it. */
const eligibilityCalls = () =>
  jest
    .mocked(makeRequest)
    .mock.calls.filter(([request]) =>
      request.url.includes("/enrollment-eligible/"),
    )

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

const getSection = () =>
  screen.getByRole("region", { name: "Name and address" })
const textbox = (name: string) => screen.getByRole("textbox", { name })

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

  test("submitting the incomplete form saves and continues, keeping the form open for checkout", async () => {
    setupUser({ compliance_missing_fields: ["city"] })
    const onContinue = jest.fn()
    renderWithProviders(<Harness onContinue={onContinue} />)
    const city = await screen.findByRole("textbox", { name: "City" })

    await user.click(screen.getByRole("button", { name: "Submit" }))

    await waitFor(() => expect(onContinue).toHaveBeenCalledTimes(1))
    expect(patchCalls()).toHaveLength(1)
    expect(city).toBeInTheDocument()
    expect(eligibilityCalls()).toHaveLength(0)
  })

  test("Edit opens the form with focus on the first field", async () => {
    setupUser()
    renderWithProviders(<Harness />)

    await user.click(await screen.findByRole("button", { name: "Edit" }))

    await waitFor(() => expect(textbox("First Name")).toHaveFocus())
  })

  test("Save writes the profile and shows the new address with focus on Edit", async () => {
    setupUser()
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Save" }))

    const edit = await screen.findByRole("button", { name: "Edit" })
    expect(getSection()).toHaveTextContent("Leeds")
    expect(edit).toHaveFocus()
    expect(eligibilityCalls()).toHaveLength(0)
  })

  test("a failed Save keeps the form open with the entered address and says so", async () => {
    setupUser()
    setMockResponse.patch(mitxUrls.userMe.get(), null, { code: 400 })
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Save" }))

    await screen.findByText(
      "There was a problem saving your details. Please try again later.",
    )
    expect(textbox("City")).toHaveValue("Leeds")
    expect(
      screen.queryByRole("button", { name: "Edit" }),
    ).not.toBeInTheDocument()
  })

  test("Cancel shows the saved address with focus on Edit", async () => {
    setupUser()
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.click(screen.getByRole("button", { name: "Cancel" }))

    const edit = await screen.findByRole("button", { name: "Edit" })
    expect(getSection()).toHaveTextContent("London")
    expect(edit).toHaveFocus()
    expect(patchCalls()).toHaveLength(0)
  })

  test("double-clicking Save saves once", async () => {
    setupUser()
    renderWithProviders(<Harness />)
    await editCity("Leeds")

    await user.dblClick(screen.getByRole("button", { name: "Save" }))

    await screen.findByRole("button", { name: "Edit" })
    expect(patchCalls()).toHaveLength(1)
  })
})
