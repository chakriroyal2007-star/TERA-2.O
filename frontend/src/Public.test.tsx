import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReportPage, Landing, TrackPage } from "./Public";
import { Login } from "./Auth";
vi.mock("./Map", () => ({ Map: () => null }));
function mount(node: React.ReactNode) {
  return render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <MemoryRouter>{node}</MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => vi.unstubAllGlobals());
describe("Public workflows", () => {
  it("offers reporting without requiring sign in", () => {
    mount(<Landing />);
    expect(
      screen.getByRole("link", { name: /Report an emergency/ }),
    ).toHaveAttribute("href", "/report");
  });
  it("validates emergency detail before contacting backend", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    mount(<ReportPage />);
    fireEvent.click(
      screen.getByRole("button", { name: /Submit emergency report/ }),
    );
    await waitFor(() => expect(screen.getAllByRole("alert")).toHaveLength(2));
    expect(fetch).not.toHaveBeenCalledWith(
      expect.stringContaining("/incidents"),
      expect.anything(),
    );
  });
  it("does not claim that unconfigured Google authentication works", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue({
          ok: true,
          json: async () => ({ google: false, email: true }),
        }),
    );
    mount(<Login />);
    await screen.findByText(
      "Google sign-in is currently unavailable. Sign in with your email below.",
    );
    expect(
      screen.queryByRole("link", { name: "Continue with Google" }),
    ).not.toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
  });
  it("offers Google sign-in when the backend reports it configured", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ google: true, email: true }),
    }));
    mount(<Login />);
    expect(await screen.findByRole("link", { name: "Continue with Google" }))
      .toHaveAttribute("href", "/api/v1/auth/google");
  });
  it("shows server errors instead of a success screen", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue({
          ok: false,
          status: 503,
          json: async () => ({ detail: "Reporting service unavailable" }),
        }),
    );
    mount(<ReportPage />);
    fireEvent.change(screen.getByLabelText("What is happening?"), {
      target: { value: "A clear emergency description" },
    });
    fireEvent.change(screen.getByLabelText("Address or nearby landmark"), {
      target: { value: "A known location" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Submit emergency report/ }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Reporting service unavailable",
    );
  });
  it("displays ETA and response route on public tracking page", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          status: "en_route",
          created_at: "2026-11-15T12:00:00Z",
          timeline: [{ kind: "incident.verified", at: "2026-11-15T12:01:00Z" }],
          eta_label: "12 min from recent GPS",
          eta_source: "live_road",
          eta_seconds: 720,
          distance_meters: 5400,
          route_polyline: [
            [17.385, 78.486],
            [17.44, 78.348],
          ],
        }),
      }),
    );
    render(
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <MemoryRouter initialEntries={["/track/TRK-TEST1234"]}>
          <Routes>
            <Route path="/track/:code" element={<TrackPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("12 min from recent GPS")).toBeInTheDocument();
    expect(screen.getByText(/Road distance to incident: 5.4 km/)).toBeInTheDocument();
  });
});
