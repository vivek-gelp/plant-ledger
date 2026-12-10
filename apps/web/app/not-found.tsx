import Link from "next/link";
export default function NotFound() {
  return (<><h1>Plant not found</h1><p>It may not exist, or you may not have access. <Link href="/">All plants</Link></p></>);
}
