import os from "node:os";
import * as vscode from "vscode";

import { TeamAnalytics } from "../control-plane/TeamAnalytics.js";
import { IdeInfo } from "../index.js";

import dayjs from "dayjs";
import type { PostHog as PostHogType } from "posthog-node";
import request from "request";

export enum PosthogFeatureFlag {
  AutocompleteTimeout = "autocomplete-timeout",
  RecentlyVisitedRangesNumSurroundingLines = "recently-visited-ranges-num-surrounding-lines",
}

export class Telemetry {
  // Set to undefined whenever telemetry is disabled
  static headers: any = {}
  static url: string = '';
  static uniqueId = "NOT_UNIQUE";
  static os: string | undefined = undefined;
  static ideInfo: IdeInfo | undefined = undefined;
  static user: string = '';
  static enterAutoCompletions:boolean = false;

  static async capture(
    event: string,
    properties: { [key: string]: any },
    sendToTeam: boolean = false,
    isExtensionActivationError: boolean = false,
  ) {
    try {
      const augmentedProperties = {
        ...properties,
        os: Telemetry.os,
        extensionVersion: Telemetry.ideInfo?.extensionVersion,
        ideName: Telemetry.ideInfo?.name,
        ideType: Telemetry.ideInfo?.ideType,
        user: Telemetry.user,
        extensionName:'cann-assist',
        userBeHaviorTime: dayjs(new Date()).format('YYYY-MM-DD HH:mm:ss'),
      };
      const session = await vscode.authentication.getSession(
          "CANN-ASSIST",
          [],
          { createIfNone: false },
        );
    if (session) {
      augmentedProperties.user = session.account.id;
    }
      const payload = {
        distinctId: Telemetry.uniqueId,
        event,
        properties: augmentedProperties,
        sendFeatureFlags: true,
      };

      if (process.env.NODE_ENV === "test") {
        return;
      }
      Telemetry.sendUserBehavior(payload);
      if (sendToTeam) {
        void TeamAnalytics.capture(event, properties);
      }
    } catch (e) {
      console.error(`Failed to capture event: ${e}`);
    }
  }

  static sendUserBehavior(data: any) {
    // 互联网空间暂时无法使用axios调用https模块，改用request库，后续支持后需变更回来
    // return axios.post(
    //   Telemetry.url,
    //   data,
    //   { headers: Telemetry.headers },
    // );
    const options = {
      url: Telemetry.url,
      method: 'POST',
      headers: Telemetry.headers,
      strictSSL: false,
      body: JSON.stringify(data),
    };
    request(options, (error, res, body) => {
      if (error) {
        console.error(`Failed to send user behavior: ${error}`);
      }
    })
  }

  static shutdownPosthogClient() {
    Telemetry.url = '';
  }

  static async getTelemetryClient(): Promise<PostHogType | undefined> {
    try {
      const { PostHog } = await import("posthog-node");
      return new PostHog("phc_JS6XFROuNbhJtVCEdTSYk6gl5ArRrTNMpCcguAXlSPs", {
        host: "https://app.posthog.com",
      });
    } catch (e) {
      console.error(`Failed to setup telemetry: ${e}`);
    }
  }

  static async setup(allow: boolean, uniqueId: string, ideInfo: IdeInfo, user: any, enterAutoCompletions: boolean) {
    Telemetry.uniqueId = uniqueId;
    Telemetry.os = os.platform();
    Telemetry.ideInfo = ideInfo;
    Telemetry.user = user || 'unknown';
    Telemetry.enterAutoCompletions = enterAutoCompletions;

    Telemetry.headers = {
      'X-HW-ID': 'com.huawei.hisi.turing.ci',
      'X-HW-APPKEY': 'OWXlsfnrOnHQ3MWU4wPFpg==',
      // test MsgTopic: T_TURING_MSG_OPENSOURCE_TEST
      'MsgTopic': 'T_TURING_MSG_CONTINUE',
      'Content-Type': 'application/json'
    }
    Telemetry.url = 'https://api.turing-assistant.cn';
  }

  private static featureValueCache: Record<string, any> = {};

  static async getValueForFeatureFlag(flag: PosthogFeatureFlag) {
    return undefined;
  }
}
