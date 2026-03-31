import { DEFAULT_QUOTA } from "core/config/default";
import { useContext, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import styled from "styled-components";
import { table } from "table";
import { lightGray, vscBackground, vscInputBackground } from "../components";
import { CopyIconButton } from "../components/gui/CopyIconButton";
import { PageHeader } from "../components/PageHeader";
import { IdeMessengerContext } from "../context/IdeMessenger";
import { useNavigationListener } from "../hooks/useNavigationListener";

const Th = styled.th`
  padding: 0.5rem;
  text-align: left;
  border: 1px solid ${lightGray};
`;

const Tr = styled.tr`
  &:hover {
    background-color: ${vscInputBackground};
  }

  overflow-wrap: anywhere;

  border: 1px solid ${lightGray};
`;

const Td = styled.td`
  padding: 0.5rem;
  border: 1px solid ${lightGray};
`;

function generateTable(data: unknown[][]) {
  return table(data);
}

function Stats({ showHeader = true }: { showHeader?: boolean }) {
  useNavigationListener();
  const navigate = useNavigate();
  const ideMessenger = useContext(IdeMessengerContext);
  const { t } = useTranslation();

  const [days, setDays] = useState<
    { day: string; builtInTokens: number; personalTokens: number; promptTokens: number; generatedTokens: number }[]
  >([]);
  const [builtInDays, setBuiltInDays] = useState<
    { day: string; promptTokens: number; generatedTokens: number }[]
  >([]);
  const [models, setModels] = useState<
    { modelTitle: string; modelName: string; provider: string; promptTokens: number; generatedTokens: number; isBuiltIn: number }[]
  >([]);

  // 从localStorage读取quota
  const getQuota = (): number => {
    const quotaStr = localStorage.getItem("daily_quota");
    return quotaStr ? parseInt(quotaStr, 10) : DEFAULT_QUOTA;
  };

  useEffect(() => {
    console.log("[GUI] Requesting stats/getTokensPerDayByModelType");
    ideMessenger.request("stats/getTokensPerDayByModelType", undefined).then((result) => {
      console.log("[GUI] getTokensPerDayByModelType result:", result);
      result.status === "success" && setDays(result.content);
    }).catch((err) => {
      console.error("[GUI] getTokensPerDayByModelType error:", err);
    });
    console.log("[stats] Requesting stats/getTokensPerDayBuiltIn");
    ideMessenger.request("stats/getTokensPerDayBuiltIn", undefined).then((result) => {
      console.log("[stats] getTokensPerDayBuiltIn result:", result);
      result.status === "success" && setBuiltInDays(result.content);
    });
  }, []);

  useEffect(() => {
    console.log("[GUI] Requesting stats/getTokensPerModelWithBuiltInFlag");
    ideMessenger
      .request("stats/getTokensPerModelWithBuiltInFlag", undefined)
      .then((result) => {
        console.log("[GUI] getTokensPerModelWithBuiltInFlag result:", result);
        result.status === "success" && setModels(result.content);
      }).catch((err) => {
        console.error("[GUI] getTokensPerModelWithBuiltInFlag error:", err);
      });
  }, []);

  return (
    <div
      style={{
        backgroundColor: vscBackground,
      }}
    >
      {showHeader && <PageHeader title={t('stats.title')} onTitleClick={() => navigate(-1)} showBorder />}

      <div className="p-2">
        {/* 简单配额显示 */}
        <div className="mb-6 p-4 bg-vsc-editor-background rounded-lg border border-gray-200">
          <h2 className="text-lg font-semibold mb-4">{t('stats.dailyTokenQuota')}</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="text-center">
              <div className="text-2xl font-bold text-blue-600">
                {getQuota().toLocaleString()}
              </div>
              <div className="text-sm text-gray-500">{t('stats.dailyQuota')}</div>
            </div>
            <div className="text-center">
              <div className="text-2xl font-bold text-green-600">
                {(() => {
                  const today = new Date().toISOString().split('T')[0];
                  const todayData = builtInDays.find((day) => day.day === today);
                  return todayData ? (todayData.promptTokens + todayData.generatedTokens).toLocaleString() : '0';
                })()}
              </div>
              <div className="text-sm text-gray-500">内置模型已使用</div>
            </div>
            <div className="text-center">
              <div className="text-2xl font-bold text-blue-600">
                {(() => {
                  const today = new Date().toISOString().split('T')[0];
                  const todayData = builtInDays.find((day) => day.day === today);
                  const usedTokens = todayData ? todayData.promptTokens + todayData.generatedTokens : 0;
                  return (getQuota() - usedTokens).toLocaleString();
                })()}
              </div>
              <div className="text-sm text-gray-500">{t('stats.remainingTokens')}</div>
            </div>
          </div>
          <div className="text-xs text-gray-500 mt-2">
            配额仅计算内置模型的token消耗。个人模型消耗不计入配额。
          </div>
        </div>

        <div className="flex items-center gap-2">
          <h2 className="ml-2">{t('stats.tokensPerDay')}</h2>
          <CopyIconButton
            text={generateTable(
              ([[t('stats.day'), '内置模型Token', '个人模型Token', t('stats.generatedTokens'), t('stats.promptTokens')]] as any).concat(
                days.map((day) => {
                  const builtInDay = builtInDays.find(bd => bd.day === day.day);
                  const builtInTokens = builtInDay ? builtInDay.promptTokens + builtInDay.generatedTokens : 0;
                  const personalTokens = (day.promptTokens + day.generatedTokens) - builtInTokens;
                  return [
                    day.day,
                    builtInTokens,
                    personalTokens,
                    day.generatedTokens,
                    day.promptTokens,
                  ];
                }),
              ),
            )}
          />
        </div>
        <table className="w-full border-collapse">
          <thead>
            <Tr>
              <Th>{t('stats.day')}</Th>
              <Th>内置模型Token</Th>
              <Th>个人模型Token</Th>
              <Th>{t('stats.generatedTokens')}</Th>
              <Th>{t('stats.promptTokens')}</Th>
            </Tr>
          </thead>
          <tbody>
            {days.map((day) => {
              const builtInDay = builtInDays.find(bd => bd.day === day.day);
              const builtInTokens = builtInDay ? builtInDay.promptTokens + builtInDay.generatedTokens : 0;
              const personalTokens = (day.promptTokens + day.generatedTokens) - builtInTokens;
              console.log(`[stats] Day ${day.day}: builtInTokens=${builtInTokens}, personalTokens=${personalTokens}, total=${day.promptTokens + day.generatedTokens}`);
              return (
                <Tr key={day.day} className="">
                  <Td>{day.day}</Td>
                  <Td>{builtInTokens.toLocaleString()}</Td>
                  <Td>{personalTokens.toLocaleString()}</Td>
                  <Td>{day.generatedTokens.toLocaleString()}</Td>
                  <Td>{day.promptTokens.toLocaleString()}</Td>
                </Tr>
              );
            })}
          </tbody>
        </table>

        <div className="flex items-center gap-2">
          <h2 className="ml-2">{t('stats.tokensPerModel')}</h2>
          <CopyIconButton
            text={generateTable(
              ([[t('stats.modelTitle'), t('stats.model'), 'Provider', t('stats.generatedTokens'), t('stats.promptTokens'), '类型']] as any).concat(
                models.map((model) => [
                  model.modelTitle,
                  model.modelName,
                  model.provider,
                  model.generatedTokens,
                  model.promptTokens,
                  model.isBuiltIn ? '内置' : '个人',
                ]),
              ),
            )}
          />
        </div>
        <table className="w-full border-collapse">
          <thead>
            <Tr>
              <Th>{t('stats.modelTitle')}</Th>
              <Th>{t('stats.model')}</Th>
              <Th>Provider</Th>
              <Th>{t('stats.generatedTokens')}</Th>
              <Th>{t('stats.promptTokens')}</Th>
              <Th>类型</Th>
            </Tr>
          </thead>
          <tbody>
            {models.map((model) => (
              <Tr key={`${model.modelTitle}-${model.modelName}-${model.provider}`} className="">
                <Td>{model.modelTitle}</Td>
                <Td>{model.modelName}</Td>
                <Td>{model.provider}</Td>
                <Td>{model.generatedTokens.toLocaleString()}</Td>
                <Td>{model.promptTokens.toLocaleString()}</Td>
                <Td>
                  <span className={`px-2 py-1 rounded text-xs ${model.isBuiltIn ? 'bg-green-100 text-green-800' : 'bg-purple-100 text-purple-800'}`}>
                    {model.isBuiltIn ? '内置' : '个人'}
                  </span>
                </Td>
              </Tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default Stats;