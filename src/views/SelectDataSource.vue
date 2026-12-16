<template>
  <main class="select-data-source">
    <WidgetHook id="view-select-data-source-start" />
    <b-form @submit.prevent="go">
      <b-form-group
        id="select" :label="$t('index.specifyCatalog')" label-for="url"
        :invalid-feedback="error" :state="valid"
        class="mb-3"
      >
        <b-form-input 
          id="url" 
          type="url" 
          :model-value="url" 
          @update:model-value="setUrl"
          placeholder="https://..."
        />
      </b-form-group>
      <b-button type="submit" variant="primary">{{ $t('index.load') }}</b-button>
    </b-form>
    <hr v-if="stacIndex.length > 0">
    <b-form-group v-if="stacIndex.length > 0" class="stac-index">
      <template #label>
        <span>... or select one of the stac-geoparquet examples:</span>
      </template>
      <b-list-group>
        <template v-for="catalog in stacIndex" :key="catalog.id">
          <b-list-group-item
            v-if="show(catalog)" button
            :active="url === catalog.url"
            @click="open(catalog.url)"
          >
            <div class="d-flex justify-content-between align-items-baseline mb-1">
              <strong>{{ catalog.title }}</strong>
              <b-badge variant="info">stac-geoparquet</b-badge>
            </div>
            <Description :description="catalog.summary" compact />
          </b-list-group-item>
        </template>
      </b-list-group>
    </b-form-group>
  </main>
</template>

<script>
import { mapGetters } from "vuex";
import { defineComponent } from 'vue';
import Description from '../components/Description.vue';
import Utils from '../utils';
const examples = [
  {
    id: 'collections',
    title: 'Collections of the examples (proposal for stac-geoparquet Collections)',
    url: new URL(`${import.meta.env.BASE_URL}examples/collections.parquet`, window.location.origin).toString(),
    summary: 'The original Collections of five examples below in a stac-geoparquet file as proposed in [stac-geoparquet-spec#52](https://github.com/radiantearth/stac-geoparquet-spec/pull/52), each with an asset (role `collection-mirror`) that leads to its Items'
  },
  {
    id: 'dep',
    title: 'Digital Earth Pacific: Aboveground Carbon (Sentinel-2, 10 m)',
    url: 'https://dep-public-data.s3.us-west-2.amazonaws.com/dep_s2_agc/0-1-5/dep_s2_agc_0-1-5_items.parquet',
    summary: '4,097 items, 0.5 MB, items crossing the antimeridian'
  },
  {
    id: 'naip',
    title: 'NAIP (sample)',
    url: 'https://raw.githubusercontent.com/developmentseed/labs-375-stac-geoparquet-backend/refs/heads/main/data/naip.parquet',
    summary: '10,000 items in AZ, CO, KS, NE, NM, OK, UT and WY, 1.9 MB'
  },
  {
    id: 'hls',
    title: 'HLS Landsat (HLSL30 v2.0), May 2025',
    url: 'https://nasa-maap-data-store.s3.us-west-2.amazonaws.com/file-staging/nasa-map/hls-stac-geoparquet-archive/v2/HLSL30_2.0/year=2025/month=5/HLSL30_2.0-2025-5.parquet',
    summary: '171,586 items, 40 MB, from the [HLS STAC GeoParquet Archive](https://maap-project.github.io/hls-stac-geoparquet-archive/)'
  },
  {
    id: 's2-2024-01',
    title: 'Sentinel-2 L2A, January 2024',
    url: 'https://data.source.coop/developmentseed/stac-geoparquet/sentinel-2-layout-benchmark-2023-2024-dd27913/H/year=2024/month=01/sentinel-2-l2a-2024-01.parquet',
    summary: '297,467 items, 190 MB, copied from Microsoft Planetary Computer by [Development Seed](https://source.coop/developmentseed/stac-geoparquet)'
  },
  {
    id: 's2-2024-q1',
    title: 'Sentinel-2 L2A, Q1 2024',
    url: 'https://data.source.coop/developmentseed/stac-geoparquet/sentinel-2-layout-benchmark-2023-2024-dd27913/B/year=2024/quarter=Q1/sentinel-2-l2a-2024-Q1.parquet',
    summary: '1,017,006 items, 592 MB, copied from Microsoft Planetary Computer by [Development Seed](https://source.coop/developmentseed/stac-geoparquet)'
  },
  {
    id: 'landsat-slim',
    title: 'Landsat Collection 2 Level-2 (slim)',
    url: 'https://data.source.coop/cholmes/stac-geoparquet-public/slim/landsat-stac.parquet',
    summary: '8,467,250 items, 1.3 GB, without assets'
  },
  {
    id: 's2-slim',
    title: 'Sentinel-2 L2A (slim)',
    url: 'https://data.source.coop/cholmes/stac-geoparquet-public/slim/s2-stac.parquet',
    summary: '28,146,662 items, 7 GB, without assets'
  }
];

export default defineComponent({
  name: "SelectDataSource",
  components: {
    Description
  },
  data() {
    return {
      url: '',
      stacIndex: []
    };
  },
  computed: {
    ...mapGetters(['toBrowserPath']),
    valid() {
      if (this.url.length === 0) {
        return null;
      }
      return !this.error;
    },
    error() {
      if (!this.url) {
        return null;
      }
      try {
        let url = new URL(this.url);
        if (!url.protocol) {
          return this.$t('index.urlMissingProtocol');
        }
        else if (!url.host) {
          return this.$t('index.urlMissingHost');
        }
        return null;
      } catch (error) {
        return this.$t('index.urlInvalid', { error: error.message });
      }
    }
  },
  created() {
    // Reset loaded STAC catalog
    this.$store.commit('resetCatalog', true);
    // Demo: stac-geoparquet examples instead of STAC Index
    this.stacIndex = examples;
  },
  methods: {
    show(catalog) {
      if (catalog.access === 'private') {
        return false;
      }
      else if(!this.url) {
        return true;
      }

      return Utils.search(this.url, [catalog.title, catalog.url]);
    },
    setUrl(url) {
      this.url = url;
    },
    open(url) {
      this.url = url;
      this.go();
    },
    go() {
      if (this.url) {
        this.$router.push(this.toBrowserPath(this.url));  // Vue Router navigation
      }
    }
  }
});
</script>

<style lang="scss">
@import '../theme/variables.scss';

#stac-browser .select-data-source {
  display: flex;
  flex-direction: column;
  flex: 1;
  overflow: hidden;

  hr {
    width: 100%;
  }

  .stac-index {
    margin: 0;
    display: flex;
    flex-direction: column;
    flex: 1;
    overflow: hidden;

    > div {
      display: flex;
      flex-direction: column;
      flex: 1;
      overflow: auto;
      border-radius: $border-radius;

      .list-group {
        width: 100%;

        .list-group-item {
          border: 0;
          border-bottom: 1px solid rgba(0,0,0,.125);
        }

        .active .styled-description a {
          color: white;
        }
      }
    }
  }
}
</style>
