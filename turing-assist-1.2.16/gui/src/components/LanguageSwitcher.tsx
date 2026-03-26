import { useTranslation } from "react-i18next";
import {
    Listbox,
    ListboxButton,
    ListboxOption,
    ListboxOptions,
} from "./ui";

const languages = [
  { code: "zh-CN", name: "简体中文" },
  { code: "en-US", name: "English" },
];

export default function LanguageSwitcher() {
  const { i18n } = useTranslation();

  const currentLanguage = languages.find((lang) => lang.code === i18n.language);

  return (
    <Listbox
      value={i18n.language}
      onChange={(value) => i18n.changeLanguage(value)}
    >
      <ListboxButton className="flex items-center gap-2 px-3 py-2 rounded-md hover:bg-gray-100 dark:hover:bg-gray-700">
        <span>{currentLanguage?.name}</span>
      </ListboxButton>
      <ListboxOptions className="absolute right-0 mt-2 w-40 bg-white dark:bg-gray-800 rounded-md shadow-lg z-50">
        {languages.map((lang) => (
          <ListboxOption key={lang.code} value={lang.code}>
            {lang.name}
          </ListboxOption>
        ))}
      </ListboxOptions>
    </Listbox>
  );
}