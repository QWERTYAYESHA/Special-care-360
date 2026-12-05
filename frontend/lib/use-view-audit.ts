"use client";

import { useEffect } from "react";
import { recordStudentView } from "./audit";

/**
 * Record in the audit log that the signed-in user opened a section of a child's
 * record (SRS: "comprehensive logs of all data access"). Logged once per child
 * and section per browser session; failures never affect the page.
 */
export function useStudentViewAudit(studentId: string | null | undefined, studentName: string | null | undefined, section: string): void {
  useEffect(() => {
    if (studentId) recordStudentView(studentId, studentName || "a student", section);
  }, [studentId, studentName, section]);
}
