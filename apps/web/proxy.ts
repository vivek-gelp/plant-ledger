import { NextResponse, type NextRequest } from "next/server";

// A path with a broken percent-escape (e.g. /audits/%E0%A4%A) makes Next answer 500 before any page
// runs. Answer 404 instead: it is a bad address, not a server fault.
export function proxy(req: NextRequest) {
  try {
    decodeURIComponent(req.nextUrl.pathname);
  } catch {
    return new NextResponse("Not found", { status: 404 });
  }
  return NextResponse.next();
}

export const config = { matcher: ["/plants/:path*", "/audits/:path*"] };
