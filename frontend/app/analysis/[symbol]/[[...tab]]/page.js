"use client";

import { useParams } from "next/navigation";
import Report from "../../../../components/Report";

export default function AnalysisPage() {
  const params = useParams();
  const symbol = decodeURIComponent(params.symbol || "");
  const tab = Array.isArray(params.tab) ? params.tab[0] : "summary";
  return <Report symbol={symbol} tab={tab} />;
}
