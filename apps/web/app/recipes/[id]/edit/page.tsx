"use client";

import { useParams } from "next/navigation";

import { RecipeEditor } from "./recipe-editor";

/** Edit = save as a new version (Brewfather style). The version being edited is never changed. */
export default function EditRecipe() {
  const { id } = useParams<{ id: string }>();
  return <RecipeEditor versionId={id} />;
}
