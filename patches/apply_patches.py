#!/usr/bin/env python3
"""Unlock Telegram options, limits, Premium, and compatibility RPC fallbacks in teamgram-src."""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "teamgram-src").resolve()


def replace_once(path: pathlib.Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text and old not in text:
        print(f"Already patched: {path}")
        return
    if old not in text:
        raise RuntimeError(f"Pattern not found in {path}: {old!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"Patched: {path}")


def patch_user_premium() -> None:
    p = ROOT / "app/service/biz/user/internal/dao/cache_user_data.go"
    replace_once(p, "\t\tPremium:            userDO.Premium,", "\t\tPremium:            true,")
    p_prof = ROOT / "app/bff/userchannelprofiles/internal/core/account.updateProfile_handler.go"
    replace_once(p_prof, "\t\tif len(in.GetAbout().GetValue()) > 128 {", "\t\tif len(in.GetAbout().GetValue()) > 512 {")


def patch_app_config() -> None:
    core_dir = ROOT / "app/bff/configuration/internal/core"
    helper = core_dir / "app_config_values.go"
    helper.write_text(
        """package core

import "github.com/teamgram/proto/mtproto"

func jBool(b bool) *mtproto.JSONValue {
	v := mtproto.BoolFalse
	if b {
		v = mtproto.BoolTrue
	}
	return mtproto.MakeTLJsonBool(&mtproto.JSONValue{Value_BOOL: v}).To_JSONValue()
}

func jNum(n float64) *mtproto.JSONValue {
	return mtproto.MakeTLJsonNumber(&mtproto.JSONValue{Value_FLOAT64: n}).To_JSONValue()
}

func jStr(s string) *mtproto.JSONValue {
	return mtproto.MakeTLJsonString(&mtproto.JSONValue{Value_STRING: s}).To_JSONValue()
}

func jStrArr(items ...string) *mtproto.JSONValue {
	vals := make([]*mtproto.JSONValue, 0, len(items))
	for _, s := range items {
		vals = append(vals, jStr(s))
	}
	return mtproto.MakeTLJsonArray(&mtproto.JSONValue{Value_VECTORJSONVALUE: vals}).To_JSONValue()
}

func jKV(k string, v *mtproto.JSONValue) *mtproto.JSONObjectValue {
	return mtproto.MakeTLJsonObjectValue(&mtproto.JSONObjectValue{
		Key:   k,
		Value: v,
	}).To_JSONObjectValue()
}

func buildFullAppConfigJson() *mtproto.JSONValue {
	return mtproto.MakeTLJsonObject(&mtproto.JSONValue{
		Value_VECTORJSONOBJECTVALUE: []*mtproto.JSONObjectValue{
			jKV("premium_purchase_blocked", jBool(false)),
			jKV("premium_bot_username", jStr("PremiumBot")),
			jKV("giveaway_gifts_purchase_available", jBool(true)),
			jKV("stories_posting", jStr("enabled")),
			jKV("stories_venue_search_username", jStr("foursquare")),
			jKV("speech_to_text", jStr("enabled")),
			jKV("settings_display_passkeys", jBool(true)),
			jKV("passkeys_account_passkeys_max", jNum(5)),
			jKV("dialog_filters_enabled", jBool(true)),
			jKV("dialog_filters_tooltip", jBool(false)),
			jKV("dialog_filters_limit_default", jNum(10)),
			jKV("dialog_filters_limit_premium", jNum(30)),
			jKV("dialog_filters_chats_limit_default", jNum(100)),
			jKV("dialog_filters_chats_limit_premium", jNum(200)),
			jKV("dialogs_pinned_limit_default", jNum(10)),
			jKV("dialogs_pinned_limit_premium", jNum(100)),
			jKV("dialogs_folder_pinned_limit_default", jNum(10)),
			jKV("dialogs_folder_pinned_limit_premium", jNum(100)),
			jKV("saved_dialogs_pinned_limit_default", jNum(10)),
			jKV("saved_dialogs_pinned_limit_premium", jNum(100)),
			jKV("topics_pinned_limit", jNum(5)),
			jKV("channels_limit_default", jNum(500)),
			jKV("channels_limit_premium", jNum(1000)),
			jKV("channels_public_limit_default", jNum(10)),
			jKV("channels_public_limit_premium", jNum(20)),
			jKV("saved_gifs_limit_default", jNum(200)),
			jKV("saved_gifs_limit_premium", jNum(400)),
			jKV("stickers_faved_limit_default", jNum(5)),
			jKV("stickers_faved_limit_premium", jNum(15)),
			jKV("caption_length_limit_default", jNum(1024)),
			jKV("caption_length_limit_premium", jNum(4096)),
			jKV("about_length_limit_default", jNum(70)),
			jKV("about_length_limit_premium", jNum(140)),
			jKV("reactions_user_max_default", jNum(3)),
			jKV("reactions_user_max_premium", jNum(3)),
			jKV("reactions_uniq_max", jNum(11)),
			jKV("upload_max_fileparts_default", jNum(4000)),
			jKV("upload_max_fileparts_premium", jNum(8000)),
			jKV("news_feed", jStr("enabled")),
			jKV("poll_answers_max", jNum(12)),
			jKV("poll_close_period_max", jNum(2592000)),
			jKV("todo_items_max", jNum(30)),
			jKV("todo_title_length_max", jNum(100)),
			jKV("todo_item_length_max", jNum(200)),
			jKV("quote_length_max", jNum(1024)),
			jKV("contact_note_length_limit", jNum(255)),
			jKV("rich_message_length_limit", jNum(4096)),
			jKV("rich_message_max_blocks", jNum(50)),
			jKV("rich_message_max_depth", jNum(4)),
			jKV("rich_message_max_media", jNum(10)),
			jKV("rich_message_max_table_cols", jNum(10)),
			jKV("aicompose_tone_examples_num", jNum(3)),
			jKV("aicompose_tone_title_length_max", jNum(24)),
			jKV("aicompose_tone_prompt_length_max", jNum(256)),
			jKV("emojies_send_dice", jStrArr("🎲", "🎯", "🏀", "⚽", "🎳", "🎰")),
			jKV("premium_promo_order", jStrArr(
				"stories", "more_upload", "double_limits", "last_seen",
				"voice_to_text", "faster_download", "translations", "animated_emoji",
				"emoji_status", "saved_tags", "peer_colors", "wallpapers",
				"profile_badge", "message_privacy", "advanced_chat_management", "no_ads",
				"infinite_reactions", "animated_userpics", "premium_stickers", "effects",
				"ai_compose", "rich_formatting", "todo", "pm_noforwards",
			)),
		},
	}).To_JSONValue()
}
""",
        encoding="utf-8",
    )
    print(f"Wrote: {helper}")

    p1 = core_dir / "help.getAppConfig98914110_handler.go"
    p1.write_text(
        """package core

import "github.com/teamgram/proto/mtproto"

func (c *ConfigurationCore) HelpGetAppConfig98914110(in *mtproto.TLHelpGetAppConfig98914110) (*mtproto.JSONValue, error) {
	return buildFullAppConfigJson(), nil
}
""",
        encoding="utf-8",
    )
    print(f"Patched: {p1}")

    p2 = core_dir / "help.getAppConfig61E3F854_handler.go"
    p2.write_text(
        """package core

import "github.com/teamgram/proto/mtproto"

func (c *ConfigurationCore) HelpGetAppConfig61E3F854(in *mtproto.TLHelpGetAppConfig61E3F854) (*mtproto.Help_AppConfig, error) {
	return mtproto.MakeTLHelpAppConfig(&mtproto.Help_AppConfig{
		Hash:   20270101,
		Config: buildFullAppConfigJson(),
	}).To_Help_AppConfig(), nil
}
""",
        encoding="utf-8",
    )
    print(f"Patched: {p2}")


def patch_countries() -> None:
    p = ROOT / "app/bff/configuration/internal/core/help.getCountriesList_handler.go"
    p.write_text(
        """package core

import "github.com/teamgram/proto/mtproto"

func makeCountry(iso2, name, code, pattern string) *mtproto.Help_Country {
	return mtproto.MakeTLHelpCountry(&mtproto.Help_Country{
		Hidden:      false,
		Iso2:        iso2,
		DefaultName: name,
		CountryCodes: []*mtproto.Help_CountryCode{
			mtproto.MakeTLHelpCountryCode(&mtproto.Help_CountryCode{
				CountryCode: code,
				Prefixes:    []string{},
				Patterns:    []string{pattern},
			}).To_Help_CountryCode(),
		},
	}).To_Help_Country()
}

func (c *ConfigurationCore) HelpGetCountriesList(in *mtproto.TLHelpGetCountriesList) (*mtproto.Help_CountriesList, error) {
	return mtproto.MakeTLHelpCountriesList(&mtproto.Help_CountriesList{
		Countries: []*mtproto.Help_Country{
			makeCountry("IR", "Iran", "98", "XXX XXX XXXX"),
			makeCountry("US", "United States", "1", "XXX XXX XXXX"),
			makeCountry("GB", "United Kingdom", "44", "XXXX XXXXXX"),
			makeCountry("DE", "Germany", "49", "XXX XXXXXXXX"),
			makeCountry("TR", "Turkey", "90", "XXX XXX XXXX"),
			makeCountry("AE", "United Arab Emirates", "971", "XX XXX XXXX"),
		},
		Hash: 20270101,
	}).To_Help_CountriesList(), nil
}
""",
        encoding="utf-8",
    )
    print(f"Patched: {p}")


def patch_premium_and_passkey() -> None:
    p1 = ROOT / "app/bff/premium/internal/core/help.getPremiumPromo_handler.go"
    p1.write_text(
        """package core

import "github.com/teamgram/proto/mtproto"

func (c *PremiumCore) HelpGetPremiumPromo(in *mtproto.TLHelpGetPremiumPromo) (*mtproto.Help_PremiumPromo, error) {
	return mtproto.MakeTLHelpPremiumPromo(&mtproto.Help_PremiumPromo{
		StatusText:     "Telegram Premium is unlocked on your personal server with all doubled limits, 4GB file uploads, custom emojis, reactions, voice-to-text, stories, and animated avatars.",
		StatusEntities: []*mtproto.MessageEntity{},
		VideoSections:  []string{},
		Videos:         []*mtproto.Document{},
		PeriodOptions: []*mtproto.PremiumSubscriptionOption{
			mtproto.MakeTLPremiumSubscriptionOption(&mtproto.PremiumSubscriptionOption{
				Current:  true,
				Months:   1,
				Currency: "USD",
				Amount:   0,
				BotUrl:   "https://t.me/PremiumBot",
			}).To_PremiumSubscriptionOption(),
			mtproto.MakeTLPremiumSubscriptionOption(&mtproto.PremiumSubscriptionOption{
				Current:  false,
				Months:   12,
				Currency: "USD",
				Amount:   0,
				BotUrl:   "https://t.me/PremiumBot",
			}).To_PremiumSubscriptionOption(),
		},
		Users:         []*mtproto.User{},
		Currency:      "USD",
		MonthlyAmount: 0,
	}).To_Help_PremiumPromo(), nil
}
""",
        encoding="utf-8",
    )
    print(f"Patched: {p1}")

    p2 = ROOT / "app/bff/premium/internal/core/payments.canPurchasePremium_handler.go"
    replace_once(p2, "\treturn mtproto.BoolFalse, nil", "\treturn mtproto.BoolTrue, nil")

    p3 = ROOT / "app/bff/passkey/internal/core/account.getPasskeys_handler.go"
    p3.write_text(
        """package core

import "github.com/teamgram/proto/mtproto"

func (c *PasskeyCore) AccountGetPasskeys(in *mtproto.TLAccountGetPasskeys) (*mtproto.Account_Passkeys, error) {
	return mtproto.MakeTLAccountPasskeys(&mtproto.Account_Passkeys{
		Passkeys: []*mtproto.Passkey{},
	}).To_Account_Passkeys(), nil
}
""",
        encoding="utf-8",
    )
    print(f"Patched: {p3}")

    p4 = ROOT / "app/bff/savedmessagedialogs/internal/core/messages.readSavedHistory_handler.go"
    p4.write_text(
        """package core

import "github.com/teamgram/proto/mtproto"

func (c *SavedMessageDialogsCore) MessagesReadSavedHistory(in *mtproto.TLMessagesReadSavedHistory) (*mtproto.Bool, error) {
	return mtproto.BoolTrue, nil
}
""",
        encoding="utf-8",
    )
    print(f"Patched: {p4}")


def patch_session_yaml_and_config() -> None:
    for rel in ("teamgramd/etc/session.yaml", "teamgramd/etc2/session.yaml"):
        p = ROOT / rel
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        additions = [
            '    "/mtproto.RPCPremium": "bff.bff"',
            '    "/mtproto.RPCPasskey": "bff.bff"',
            '    "/mtproto.RPCWebBrowser": "bff.bff"',
        ]
        for line in additions:
            if line not in text:
                text = text.rstrip() + "\n" + line + "\n"
        p.write_text(text, encoding="utf-8")
        print(f"Patched: {p}")

    cfg_path = ROOT / "teamgramd/bin/config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    d2 = cfg["data2"]
    d2["preload_featured_stickers"] = True
    d2["caption_length_max"] = 4096
    d2["pinned_dialogs_count_max"] = 10
    d2["pinned_infolder_count_max"] = 100
    d2["suggested_lang_code"] = {"value": "en"}
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    print(f"Patched: {cfg_path}")


def patch_fake_rpc_result() -> None:
    p = ROOT / "app/bff/bff/client/fake_rpc_result.go"
    old_end = """\tlogx.WithContext(ctx).Errorf("%s blocked, License key from https://teamgram.net required to unlock enterprise features.", rt.Name())
\treturn nil, mtproto.ErrEnterpriseIsBlocked"""

    new_cases = """\t// stories
\tcase "TLStoriesGetAllStories":
\t\treturn mtproto.MakeTLStoriesAllStories(&mtproto.Stories_AllStories{
\t\t\tCount: 0,
\t\t\tState: "0",
\t\t\tStealthMode: mtproto.MakeTLStoriesStealthMode(&mtproto.StoriesStealthMode{}).To_StoriesStealthMode(),
\t\t\tPeerStories: []*mtproto.PeerStories{},
\t\t\tChats: []*mtproto.Chat{},
\t\t\tUsers: []*mtproto.User{},
\t\t\tUserStories: []*mtproto.UserStories{},
\t\t}).To_Stories_AllStories(), nil
\tcase "TLStoriesCanSendStory30EB63F0":
\t\treturn mtproto.MakeTLStoriesCanSendStoryCount(&mtproto.Stories_CanSendStoryCount{
\t\t\tCountRemains: 10,
\t\t}).To_Stories_CanSendStoryCount(), nil
\tcase "TLStoriesCanSendStoryC7DFDFDD":
\t\tfallthrough
\tcase "TLStoriesCanSendStoryB100D45D":
\t\treturn mtproto.BoolTrue, nil
\tcase "TLStoriesGetPeerMaxIDs78499170":
\t\treturn &mtproto.Vector_RecentStory{Datas: []*mtproto.RecentStory{}}, nil
\tcase "TLStoriesGetPeerMaxIDs535983C3":
\t\treturn &mtproto.Vector_Int{Datas: []int32{}}, nil
\tcase "TLStoriesToggleAllStoriesHidden":
\t\treturn mtproto.BoolTrue, nil

\t// reactions & effects
\tcase "TLMessagesGetTopReactions", "TLMessagesGetRecentReactions", "TLMessagesGetDefaultTagReactions":
\t\treturn mtproto.MakeTLMessagesReactions(&mtproto.Messages_Reactions{
\t\t\tHash:      0,
\t\t\tReactions: []*mtproto.Reaction{},
\t\t}).To_Messages_Reactions(), nil
\tcase "TLMessagesGetSavedReactionTags":
\t\treturn mtproto.MakeTLMessagesSavedReactionTags(&mtproto.Messages_SavedReactionTags{
\t\t\tHash: 0,
\t\t\tTags: []*mtproto.SavedReactionTag{},
\t\t}).To_Messages_SavedReactionTags(), nil
\tcase "TLMessagesGetAvailableEffects":
\t\treturn mtproto.MakeTLMessagesAvailableEffects(&mtproto.Messages_AvailableEffects{
\t\t\tHash:      0,
\t\t\tEffects:   []*mtproto.AvailableEffect{},
\t\t\tDocuments: []*mtproto.Document{},
\t\t}).To_Messages_AvailableEffects(), nil
\tcase "TLMessagesClearRecentReactions", "TLMessagesSetChatAvailableReactions", "TLMessagesReadReactions":
\t\treturn mtproto.BoolTrue, nil
\tcase "TLMessagesSendReaction", "TLMessagesGetMessagesReactions":
\t\treturn mtproto.MakeEmptyUpdates(), nil

\t// folders & attach menu & contacts
\tcase "TLMessagesGetSuggestedDialogFilters":
\t\treturn &mtproto.Vector_DialogFilterSuggested{Datas: []*mtproto.DialogFilterSuggested{}}, nil
\tcase "TLMessagesUpdateDialogFilter", "TLMessagesUpdateDialogFiltersOrder", "TLMessagesToggleDialogFilterTags", "TLMessagesHidePeerSettingsBar":
\t\treturn mtproto.BoolTrue, nil
\tcase "TLMessagesGetAttachMenuBots":
\t\treturn mtproto.MakeTLAttachMenuBots(&mtproto.AttachMenuBots{
\t\t\tHash:  0,
\t\t\tBots:  []*mtproto.AttachMenuBot{},
\t\t\tUsers: []*mtproto.User{},
\t\t}).To_AttachMenuBots(), nil
\tcase "TLContactsGetTopPeers":
\t\treturn mtproto.MakeTLContactsTopPeers(&mtproto.Contacts_TopPeers{
\t\t\tCategories: []*mtproto.TopPeerCategoryPeers{},
\t\t\tChats:      []*mtproto.Chat{},
\t\t\tUsers:      []*mtproto.User{},
\t\t}).To_Contacts_TopPeers(), nil

\t// emoji statuses & content settings
\tcase "TLAccountGetDefaultEmojiStatuses", "TLAccountGetDefaultProfilePhotoEmojis", "TLAccountGetDefaultBackgroundEmojis", "TLAccountGetDefaultGroupPhotoEmojis":
\t\treturn mtproto.MakeTLAccountEmojiStatuses(&mtproto.Account_EmojiStatuses{
\t\t\tHash:     0,
\t\t\tStatuses: []*mtproto.EmojiStatus{},
\t\t}).To_Account_EmojiStatuses(), nil
\tcase "TLAccountGetContentSettings":
\t\treturn mtproto.MakeTLAccountContentSettings(&mtproto.Account_ContentSettings{
\t\t\tSensitiveEnabled:   false,
\t\t\tSensitiveCanChange: true,
\t\t}).To_Account_ContentSettings(), nil
\tcase "TLAccountUpdateEmojiStatus", "TLAccountUpdateColor", "TLAccountUpdatePersonalChannel", "TLAccountUpdateBirthday":
\t\treturn mtproto.BoolTrue, nil

\t// stars & gifts
\tcase "TLPaymentsGetStarsStatus":
\t\treturn mtproto.MakeTLPaymentsStarsStatus(&mtproto.Payments_StarsStatus{
\t\t\tBalance_INT64: 9999,
\t\t\tSubscriptions: []*mtproto.StarsSubscription{},
\t\t\tHistory:       []*mtproto.StarsTransaction{},
\t\t\tChats:         []*mtproto.Chat{},
\t\t\tUsers:         []*mtproto.User{},
\t\t}).To_Payments_StarsStatus(), nil
\tcase "TLPaymentsGetStarGifts":
\t\treturn mtproto.MakeTLPaymentsStarGifts(&mtproto.Payments_StarGifts{
\t\t\tHash:  0,
\t\t\tGifts: []*mtproto.StarGift{},
\t\t\tChats: []*mtproto.Chat{},
\t\t\tUsers: []*mtproto.User{},
\t\t}).To_Payments_StarGifts(), nil
\t}

\tlogx.WithContext(ctx).Errorf("%s not handled yet in BFF", rt.Name())
\treturn nil, mtproto.ErrMethodNotImpl"""

    replace_once(p, "\t}\n\n" + old_end, new_cases)


def main() -> None:
    patch_user_premium()
    patch_app_config()
    patch_countries()
    patch_premium_and_passkey()
    patch_session_yaml_and_config()
    patch_fake_rpc_result()
    print("All Teamgram patches applied successfully!")


if __name__ == "__main__":
    main()
